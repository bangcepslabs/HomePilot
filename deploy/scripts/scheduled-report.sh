#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
source "$SCRIPT_DIR/common.sh"
hp_require_install

report_dir="$HP_ROOT/reports"
install -d -m 0700 -- "$report_dir"
status_dir="$HP_ROOT/automation-status"
install -d -m 0755 -- "$status_dir"
status_file="$status_dir/report.json"
exec {report_lock_fd}>"$report_dir/.scheduled-report.lock"
if ! flock -n "$report_lock_fd"; then
  echo "Another scheduled HomePilot report is already running; this run was skipped."
  exit 0
fi

temporary="$(mktemp "$report_dir/.operations-report.XXXXXXXX")"
report_temporary="$(mktemp "$report_dir/.report.XXXXXXXX")"
latest_temporary="$report_dir/.latest.$$.tmp"
started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
run_status="RUNNING"
report_size_bytes=""
write_status() {
  local finished_at=""
  [[ "$run_status" == "RUNNING" ]] || finished_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  python3 - "$status_file" "$run_status" "$started_at" "$finished_at" "$report_size_bytes" <<'PY'
import json
import os
import pathlib
import stat
import sys
import tempfile
from datetime import datetime

destination = pathlib.Path(sys.argv[1])
status, started, finished, size = sys.argv[2:]
history = []
if destination.exists() or destination.is_symlink():
    metadata = destination.lstat()
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > 16_384:
        raise SystemExit("Operations report status file is invalid.")
    previous = json.loads(destination.read_text(encoding="utf-8"))
    if not isinstance(previous, dict) or previous.get("schema_version") != 1:
        raise SystemExit("Operations report status file is invalid.")
    old_history = previous.get("history", [])
    if not isinstance(old_history, list) or len(old_history) > 30:
        raise SystemExit("Operations report history is invalid.")
    for item in old_history:
        if not isinstance(item, dict) or set(item) != {
            "status", "started_at_utc", "finished_at_utc", "report_size_bytes"
        }:
            raise SystemExit("Operations report history is invalid.")
        if item["status"] not in {"SUCCEEDED", "FAILED"}:
            raise SystemExit("Operations report history is invalid.")
        if not isinstance(item["started_at_utc"], str) or not isinstance(
            item["finished_at_utc"], str
        ):
            raise SystemExit("Operations report history is invalid.")
        try:
            datetime.fromisoformat(item["started_at_utc"].replace("Z", "+00:00"))
            datetime.fromisoformat(item["finished_at_utc"].replace("Z", "+00:00"))
        except ValueError:
            raise SystemExit("Operations report history is invalid.") from None
        item_size = item["report_size_bytes"]
        if item["status"] == "SUCCEEDED":
            if not isinstance(item_size, int) or isinstance(item_size, bool) or item_size < 0:
                raise SystemExit("Operations report history is invalid.")
        elif item_size is not None:
            raise SystemExit("Operations report history is invalid.")
    history = old_history
record = {
    "status": status,
    "started_at_utc": started,
    "finished_at_utc": finished or None,
    "report_size_bytes": int(size) if size else None,
}
if status != "RUNNING":
    history = (history + [record])[-30:]
payload = {
    "schema_version": 1,
    "status": status,
    "started_at_utc": started,
    "finished_at_utc": finished or None,
    "report_size_bytes": int(size) if size else None,
    "history": history,
}
descriptor, temporary = tempfile.mkstemp(prefix=".report-status.", dir=destination.parent)
try:
    os.fchmod(descriptor, 0o644)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        json.dump(payload, output, separators=(",", ":"), sort_keys=True)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, destination)
finally:
    if os.path.exists(temporary):
        os.unlink(temporary)
PY
}
finish() {
  local exit_code="$?"
  trap - EXIT
  if [[ "$exit_code" -ne 0 ]]; then
    run_status="FAILED"
    report_size_bytes=""
  fi
  if ! write_status; then
    [[ "$exit_code" -ne 0 ]] || exit_code=1
    echo "Unable to persist scheduled report status." >&2
  fi
  rm -f -- "$temporary" "$report_temporary" "$latest_temporary"
  exit "$exit_code"
}
trap finish EXIT
write_status
if ! hp_compose exec -T app python -m homepilot.operations_report >"$temporary"; then
  echo "HomePilot operations report command failed." >&2
  exit 1
fi
python3 - "$temporary" <<'PY'
import datetime
import json
import pathlib
import sys

payload = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
required = {
    "schema_version",
    "generated_at_utc",
    "window_hours",
    "database",
    "host_metrics",
    "services",
    "incidents",
    "workers",
    "backup",
}
if not isinstance(payload, dict) or set(payload) != required or payload["schema_version"] != 1:
    raise SystemExit("Operations report schema is invalid.")
generated = datetime.datetime.fromisoformat(payload["generated_at_utc"].replace("Z", "+00:00"))
if generated.tzinfo is None or payload["window_hours"] != 24:
    raise SystemExit("Operations report timestamp or window is invalid.")
forbidden_keys = {
    "name", "target_url", "url", "credential", "credentials", "token", "password",
    "host_id", "service_id", "backup_name", "backup_sha256", "cause", "message",
}
def check(value):
    if isinstance(value, dict):
        if any(str(key).casefold() in forbidden_keys for key in value):
            raise SystemExit("Operations report contains a forbidden field.")
        for child in value.values():
            check(child)
    elif isinstance(value, list):
        for child in value:
            check(child)
check(payload)
PY

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
destination="$report_dir/homepilot-$stamp.json"
if [[ -e "$destination" ]]; then
  echo "A report already exists for this UTC timestamp; refusing to overwrite it." >&2
  exit 1
fi
install -m 0600 -- "$temporary" "$report_temporary"
mv -T -- "$report_temporary" "$destination"
install -m 0600 -- "$temporary" "$latest_temporary"
mv -f -- "$latest_temporary" "$report_dir/latest.json"
python3 - "$report_dir" <<'PY'
import datetime
import pathlib
import re
import sys

directory = pathlib.Path(sys.argv[1])
cutoff = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=90)
pattern = re.compile(r"^homepilot-(\d{8}T\d{6}Z)\.json$")
for candidate in directory.iterdir():
    match = pattern.fullmatch(candidate.name)
    if not match or not candidate.is_file() or candidate.is_symlink():
        continue
    timestamp = datetime.datetime.strptime(match.group(1), "%Y%m%dT%H%M%SZ").replace(
        tzinfo=datetime.UTC
    )
    if timestamp < cutoff:
        candidate.unlink()
PY
run_status="SUCCEEDED"
report_size_bytes="$(stat -c %s -- "$destination")"
echo "HomePilot operations report written: $destination"
