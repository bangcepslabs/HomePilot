#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
source "$SCRIPT_DIR/common.sh"
hp_require_install

report_dir="$HP_ROOT/reports"
install -d -m 0700 -- "$report_dir"
exec {report_lock_fd}>"$report_dir/.scheduled-report.lock"
if ! flock -n "$report_lock_fd"; then
  echo "Another scheduled HomePilot report is already running; this run was skipped."
  exit 0
fi

temporary="$(mktemp "$report_dir/.operations-report.XXXXXXXX")"
report_temporary="$(mktemp "$report_dir/.report.XXXXXXXX")"
latest_temporary="$report_dir/.latest.$$.tmp"
trap 'rm -f -- "$temporary" "$report_temporary" "$latest_temporary"' EXIT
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
echo "HomePilot operations report written: $destination"
