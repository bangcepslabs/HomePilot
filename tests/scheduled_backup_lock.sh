#!/usr/bin/env bash
set -Eeuo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
install_dir="$tmp/install"
mkdir -p "$install_dir/deploy/scripts" "$install_dir/deploy"
cp "$repo/deploy/scripts/"*.sh "$install_dir/deploy/scripts/"
touch "$install_dir/deploy/compose.yaml"
printf 'HOMEPILOT_IMAGE=example.invalid/homepilot:test@sha256:%064d\n' 0 > "$install_dir/.env.production"

fake_bin="$tmp/bin"
mkdir -p "$fake_bin"
cat > "$fake_bin/docker" <<'DOCKER'
#!/usr/bin/env bash
set -Eeuo pipefail
args="$*"
if [[ "$args" == "compose version" ]]; then
  exit 0
fi
if [[ "$args" == *" exec "* ]]; then
  if [[ "${HP_FAIL_DOCKER:-}" == "1" ]]; then
    exit 42
  fi
  printf 'backup-start\n' >> "$HP_FAKE_LOG"
  sleep 2
  cat "$HP_FAKE_DB"
  exit 0
fi
echo "Unexpected Docker command in scheduled backup test." >&2
exit 2
DOCKER
chmod 0700 "$fake_bin/docker"

python3 - "$tmp/source.db" <<'PY'
import sqlite3
import sys

connection = sqlite3.connect(sys.argv[1])
connection.execute("CREATE TABLE fixture (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
connection.execute("INSERT INTO fixture(value) VALUES ('isolated-backup-test')")
connection.commit()
connection.close()
PY

export PATH="$fake_bin:$PATH"
export HOMEPILOT_INSTALL_DIR="$install_dir"
export HP_FAKE_DB="$tmp/source.db"
export HP_FAKE_LOG="$tmp/docker.log"

"$install_dir/deploy/scripts/scheduled-backup.sh" > "$tmp/first.log" 2>&1 &
first_pid=$!
for _ in $(seq 1 100); do
  [[ -f "$HP_FAKE_LOG" ]] && break
  sleep 0.05
done
[[ -f "$HP_FAKE_LOG" ]] || { echo "First backup did not reach its isolated Docker fixture." >&2; exit 1; }
python3 - "$install_dir/backups" <<'PY'
import pathlib
import stat
import sys

temporary = list(pathlib.Path(sys.argv[1]).glob("homepilot-*.db.tmp.*"))
assert len(temporary) == 1
assert not temporary[0].is_symlink()
assert stat.S_IMODE(temporary[0].stat().st_mode) == 0o600
PY

set +e
"$install_dir/deploy/scripts/scheduled-backup.sh" > "$tmp/second.log" 2>&1
second_status=$?
set -e
[[ "$second_status" -eq 75 ]] || { echo "Concurrent backup was not rejected." >&2; exit 1; }
python3 - "$install_dir/backups/.last-scheduled-run.json" <<'PY'
import json
import sys

assert json.load(open(sys.argv[1], encoding="utf-8"))["status"] == "SKIPPED_LOCKED"
PY
wait "$first_pid"

backup_count="$(find "$install_dir/backups" -maxdepth 1 -type f -name 'homepilot-*.db' | wc -l)"
[[ "$backup_count" -eq 1 ]] || { echo "Expected one consistent backup; found $backup_count." >&2; exit 1; }
python3 - "$install_dir/backups" <<'PY'
import json
import pathlib
import sqlite3
import sys

root = pathlib.Path(sys.argv[1])
backup = next(root.glob("homepilot-*.db"))
assert backup.stat().st_mode & 0o777 == 0o600
assert not list(root.glob("homepilot-*.db.tmp.*"))
connection = sqlite3.connect(f"file:{backup}?mode=ro", uri=True)
assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
assert connection.execute("SELECT value FROM fixture").fetchone()[0] == "isolated-backup-test"
connection.close()
status = json.loads((root / ".last-scheduled-run.json").read_text())
assert status["status"] == "SUCCEEDED"
assert status["backup_name"] == backup.name
assert status["backup_size_bytes"] == backup.stat().st_size
assert len(status["backup_sha256"]) == 64
public = json.loads((root.parent / "automation-status" / "summary.json").read_text())
import stat
assert stat.S_IMODE((root.parent / "automation-status" / "summary.json").stat().st_mode) == 0o644
assert public["status"] == "SUCCEEDED"
assert public["backup_size_bytes"] == backup.stat().st_size
assert "backup_name" not in public and "backup_sha256" not in public
assert public["history"][-1]["status"] == "SUCCEEDED"
PY
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/automation-status.sh" > "$tmp/status.txt"
grep -q 'Scheduled backup: SUCCEEDED' "$tmp/status.txt"
sleep 1
set +e
HP_FAIL_DOCKER=1 HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/scheduled-backup.sh" > "$tmp/failure.log" 2>&1
failure_status=$?
set -e
[[ "$failure_status" -ne 0 ]] || { echo "Injected isolated backup failure unexpectedly succeeded." >&2; exit 1; }
python3 - "$install_dir/backups/.last-scheduled-run.json" <<'PY'
import json
import sys

value = json.load(open(sys.argv[1], encoding="utf-8"))
assert value["status"] == "FAILED"
assert value["exit_code"] != 0
assert value["backup_sha256"] is None
PY
set +e
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/automation-status.sh" > "$tmp/failure-status.txt"
status_exit=$?
set -e
[[ "$status_exit" -ne 0 ]] || { echo "Failed backup was reported as healthy." >&2; exit 1; }
grep -q 'Scheduled backup: FAILED' "$tmp/failure-status.txt"
python3 - "$install_dir/backups/.last-scheduled-run.json" <<'PY'
import json
import sys

path = sys.argv[1]
value = json.load(open(path, encoding="utf-8"))
value.update(
    status="SUCCEEDED",
    started_at_utc="2020-01-01T00:00:00Z",
    finished_at_utc="2020-01-01T00:01:00Z",
    backup_name="homepilot-20200101T000100Z.db",
    backup_size_bytes=1,
    backup_sha256="a" * 64,
    exit_code=0,
)
with open(path, "w", encoding="utf-8") as target:
    json.dump(value, target)
PY
set +e
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/automation-status.sh" > "$tmp/stale-status.txt"
stale_status_exit=$?
set -e
[[ "$stale_status_exit" -ne 0 ]] || { echo "A stale backup was reported as healthy." >&2; exit 1; }
grep -q 'Scheduled backup: STALE' "$tmp/stale-status.txt"
python3 - "$install_dir/backups/.last-scheduled-run.json" <<'PY'
import json
import sys

path = sys.argv[1]
value = json.load(open(path, encoding="utf-8"))
value.update(
    status="RUNNING",
    started_at_utc="2020-01-01T00:00:00Z",
    finished_at_utc=None,
    backup_name=None,
    backup_size_bytes=None,
    backup_sha256=None,
    exit_code=75,
)
with open(path, "w", encoding="utf-8") as target:
    json.dump(value, target)
PY
set +e
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/automation-status.sh" > "$tmp/stale-running-status.txt"
stale_running_exit=$?
set -e
[[ "$stale_running_exit" -ne 0 ]] || { echo "A stale running backup was reported as healthy." >&2; exit 1; }
grep -q 'Scheduled backup: STALE' "$tmp/stale-running-status.txt"
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/automation-status.sh" --history > "$tmp/history.txt"
grep -q 'SUCCEEDED' "$tmp/history.txt"
grep -q 'SKIPPED_LOCKED' "$tmp/history.txt"
grep -q 'FAILED' "$tmp/history.txt"
[[ "$(wc -l < "$tmp/history.txt")" -eq 3 ]]

# Verify that appending a new terminal event keeps the newest 30 rows and
# replaces history atomically instead of allowing unbounded growth.
python3 - "$install_dir/backups/.scheduled-run-history.jsonl" <<'PY'
import json
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
records = [
    {
        "schema_version": 1,
        "status": "SUCCEEDED",
        "started_at_utc": f"2026-12-{day:02d}T00:00:00Z",
        "finished_at_utc": f"2026-12-{day:02d}T00:01:00Z",
        "backup_size_bytes": day,
    }
    for day in range(1, 31)
]
path.write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf-8")
PY
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/scheduled-backup.sh" > "$tmp/capped-history.log" 2>&1
python3 - "$install_dir/backups/.scheduled-run-history.jsonl" "$install_dir/automation-status/summary.json" <<'PY'
import json
import pathlib
import sys

history_path, public_path = map(pathlib.Path, sys.argv[1:])
records = [json.loads(line) for line in history_path.read_text(encoding="utf-8").splitlines()]
public = json.loads(public_path.read_text(encoding="utf-8"))
assert len(records) == 30
assert records[0]["started_at_utc"] == "2026-12-02T00:00:00Z"
assert records[-1]["started_at_utc"] != "2026-12-30T00:00:00Z"
assert records[-1]["status"] == "SUCCEEDED"
assert len(public["history"]) == 30
assert public["history"][-1]["status"] == "SUCCEEDED"
assert all(set(row) == {"status", "started_at_utc", "finished_at_utc", "backup_size_bytes"} for row in public["history"])
PY
echo "Concurrent scheduled backup rejected; one isolated SQLite backup passed integrity check."
