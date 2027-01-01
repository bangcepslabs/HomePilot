#!/usr/bin/env bash
set -Eeuo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
install_dir="$tmp/install"
mkdir -p "$install_dir/deploy/scripts" "$install_dir/deploy" "$tmp/bin"
cp "$repo/deploy/scripts/"*.sh "$install_dir/deploy/scripts/"
touch "$install_dir/deploy/compose.yaml"
printf 'HOMEPILOT_IMAGE=example.invalid/homepilot:test@sha256:%064d\n' 0 > "$install_dir/.env.production"
cat > "$tmp/bin/docker" <<'DOCKER'
#!/usr/bin/env bash
set -Eeuo pipefail
args="$*"
if [[ "$args" == "compose version" ]]; then exit 0; fi
if [[ "$args" == *" exec "* ]]; then
  printf 'started\n' >> "$HP_REPORT_LOG"
  if [[ "${HP_REPORT_FAIL:-}" == "1" ]]; then exit 42; fi
  sleep 2
  cat "$HP_REPORT_FIXTURE"
  exit 0
fi
echo "Unexpected Docker command in scheduled report test." >&2
exit 2
DOCKER
chmod 0700 "$tmp/bin/docker"
python3 - "$tmp/report.json" <<'PY'
import datetime
import json
import pathlib
import sys

payload = {
    "schema_version": 1,
    "generated_at_utc": datetime.datetime.now(datetime.UTC).isoformat(),
    "window_hours": 24,
    "database": {"size_bytes": 12, "wal_size_bytes": 0},
    "host_metrics": {"aggregate_buckets": 1, "observed_samples": 1},
    "services": {"enabled_count": 1, "latest_health_counts": {"HEALTHY": 1}},
    "incidents": {"current_status_counts": {"OPEN": 0}},
    "workers": {"service_monitor": {"status": "HEALTHY"}},
    "backup": {"configured": True, "status": "SUCCEEDED"},
}
pathlib.Path(sys.argv[1]).write_text(json.dumps(payload), encoding="utf-8")
PY
export PATH="$tmp/bin:$PATH"
export HOMEPILOT_INSTALL_DIR="$install_dir"
export HP_REPORT_FIXTURE="$tmp/report.json"
export HP_REPORT_LOG="$tmp/docker.log"
mkdir -p "$install_dir/reports"

stale_stamp="$(date -u -d '120 days ago' +%Y%m%dT%H%M%SZ)"
recent_stamp="$(date -u -d '10 days ago' +%Y%m%dT%H%M%SZ)"
printf '{}' > "$install_dir/reports/homepilot-$stale_stamp.json"
printf '{}' > "$install_dir/reports/homepilot-$recent_stamp.json"

"$install_dir/deploy/scripts/scheduled-report.sh" > "$tmp/first.txt" &
first_pid=$!
for _ in $(seq 1 100); do
  [[ -f "$HP_REPORT_LOG" ]] && break
  sleep 0.02
done
"$install_dir/deploy/scripts/scheduled-report.sh" > "$tmp/second.txt"
wait "$first_pid"
grep -q 'run was skipped' "$tmp/second.txt"
[[ "$(wc -l < "$HP_REPORT_LOG")" -eq 1 ]]
[[ -f "$install_dir/reports/latest.json" ]]
python3 - "$install_dir/automation-status/report.json" <<'PY'
import json
import pathlib
import stat
import sys

path = pathlib.Path(sys.argv[1])
payload = json.loads(path.read_text(encoding="utf-8"))
assert stat.S_IMODE(path.stat().st_mode) == 0o644
assert payload["status"] == "SUCCEEDED"
assert payload["report_size_bytes"] > 0
assert set(payload) == {"schema_version", "status", "started_at_utc", "finished_at_utc", "report_size_bytes", "history"}
assert [item["status"] for item in payload["history"]] == ["SUCCEEDED"]
assert set(payload["history"][0]) == {"status", "started_at_utc", "finished_at_utc", "report_size_bytes"}
PY
[[ -f "$install_dir/reports/homepilot-$recent_stamp.json" ]]
[[ ! -e "$install_dir/reports/homepilot-$stale_stamp.json" ]]
[[ -z "$(find "$install_dir/reports" -maxdepth 1 -type f \( -name '.report.*' -o -name '.operations-report.*' -o -name '.latest.*.tmp' \) -print -quit)" ]]
python3 - "$install_dir/reports/latest.json" <<'PY'
import json
import pathlib
import stat
import sys

path = pathlib.Path(sys.argv[1])
assert stat.S_IMODE(path.stat().st_mode) == 0o600
assert json.loads(path.read_text(encoding="utf-8"))["schema_version"] == 1
PY

python3 - "$tmp/report.json" <<'PY'
import json
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
payload = json.loads(path.read_text(encoding="utf-8"))
payload["backup"]["target_url"] = "http://internal.invalid/secret"
path.write_text(json.dumps(payload), encoding="utf-8")
PY
sleep 1
if "$install_dir/deploy/scripts/scheduled-report.sh" > "$tmp/invalid.txt" 2>&1; then
  echo "Scheduled report accepted an unsafe projection." >&2
  exit 1
fi
grep -q 'forbidden field' "$tmp/invalid.txt" || {
  cat "$tmp/invalid.txt" >&2
  exit 1
}

HP_REPORT_FAIL=1
export HP_REPORT_FAIL
sleep 1
if "$install_dir/deploy/scripts/scheduled-report.sh" > "$tmp/failure.txt" 2>&1; then
  echo "Scheduled report hid a failed app command." >&2
  exit 1
fi
grep -q 'command failed' "$tmp/failure.txt"
python3 - "$install_dir/automation-status/report.json" <<'PY'
import json
import pathlib
import sys

payload = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
assert payload["status"] == "FAILED"
assert payload["finished_at_utc"]
assert payload["report_size_bytes"] is None
assert [item["status"] for item in payload["history"]] == ["SUCCEEDED", "FAILED", "FAILED"]
PY
echo "Scheduled report locking, projection, retention, and failure handling passed."
