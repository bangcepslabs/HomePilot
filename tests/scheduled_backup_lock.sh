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

set +e
"$install_dir/deploy/scripts/scheduled-backup.sh" > "$tmp/second.log" 2>&1
second_status=$?
set -e
[[ "$second_status" -eq 75 ]] || { echo "Concurrent backup was not rejected." >&2; exit 1; }
wait "$first_pid"

backup_count="$(find "$install_dir/backups" -maxdepth 1 -type f -name 'homepilot-*.db' | wc -l)"
[[ "$backup_count" -eq 1 ]] || { echo "Expected one consistent backup; found $backup_count." >&2; exit 1; }
python3 - "$install_dir/backups" <<'PY'
import pathlib
import sqlite3
import sys

backup = next(pathlib.Path(sys.argv[1]).glob("homepilot-*.db"))
connection = sqlite3.connect(f"file:{backup}?mode=ro", uri=True)
assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
assert connection.execute("SELECT value FROM fixture").fetchone()[0] == "isolated-backup-test"
connection.close()
PY
echo "Concurrent scheduled backup rejected; one isolated SQLite backup passed integrity check."
