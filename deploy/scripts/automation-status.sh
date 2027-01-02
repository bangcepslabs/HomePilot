#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install
status_file="$HP_ROOT/backups/.last-scheduled-run.json"
history_file="$HP_ROOT/backups/.scheduled-run-history.jsonl"
if [[ "${1:-}" == "--history" ]]; then
  python3 - "$history_file" <<'PY'
import json
import pathlib
import re
import sys

path = pathlib.Path(sys.argv[1])
if not path.is_file():
    print("Scheduled backup history: NO_RECORDED_RUNS")
    raise SystemExit(0)
try:
    lines = path.read_text(encoding="utf-8").splitlines()[-30:]
    records = [json.loads(line) for line in lines]
except (OSError, json.JSONDecodeError):
    print("Scheduled backup history: STATUS_UNREADABLE")
    raise SystemExit(1)
for record in records:
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        print("Scheduled backup history: STATUS_INVALID")
        raise SystemExit(1)
    if record.get("status") not in {"SUCCEEDED", "FAILED", "SKIPPED_LOCKED"}:
        print("Scheduled backup history: STATUS_INVALID")
        raise SystemExit(1)
    started = record.get("started_at_utc")
    if not isinstance(started, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", started):
        print("Scheduled backup history: STATUS_INVALID")
        raise SystemExit(1)
    size = record.get("backup_size_bytes")
    if size is not None and (not isinstance(size, int) or size < 0):
        print("Scheduled backup history: STATUS_INVALID")
        raise SystemExit(1)
    print(f"{started} {record['status']} {size if size is not None else '-'} bytes")
PY
  exit $?
elif [[ $# -gt 0 ]]; then
  echo "Usage: automation-status.sh [--history]" >&2
  exit 2
fi
if [[ ! -f "$status_file" ]]; then
  echo "Scheduled backup: NO_RECORDED_RUN"
  exit 0
fi
python3 - "$status_file" <<'PY'
import datetime
import json
import pathlib
import re
import sys

path = pathlib.Path(sys.argv[1])
try:
    with path.open(encoding="utf-8") as source:
        value = json.load(source)
except (OSError, json.JSONDecodeError):
    print("Scheduled backup: STATUS_UNREADABLE")
    raise SystemExit(1)
if not isinstance(value, dict) or value.get("schema_version") != 1:
    print("Scheduled backup: STATUS_UNSUPPORTED")
    raise SystemExit(1)
status = value.get("status")
if status not in {"RUNNING", "SUCCEEDED", "FAILED", "SKIPPED_LOCKED"}:
    print("Scheduled backup: STATUS_INVALID")
    raise SystemExit(1)
for key in ("started_at_utc", "finished_at_utc"):
    if value.get(key) is not None and (
        not isinstance(value[key], str)
        or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value[key])
    ):
        print("Scheduled backup: STATUS_INVALID")
        raise SystemExit(1)
started_at = value.get("started_at_utc")
finished_at = value.get("finished_at_utc")
reference = finished_at if status == "SUCCEEDED" else started_at
stale = False
if status in {"RUNNING", "SUCCEEDED"} and reference:
    try:
        reference_time = datetime.datetime.strptime(reference, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=datetime.timezone.utc
        )
    except ValueError:
        print("Scheduled backup: STATUS_INVALID")
        raise SystemExit(1)
    age_seconds = max(0, int((datetime.datetime.now(datetime.timezone.utc) - reference_time).total_seconds()))
    stale = (status == "SUCCEEDED" and age_seconds > 36 * 60 * 60) or (
        status == "RUNNING" and age_seconds > 2 * 60 * 60
    )
name = value.get("backup_name")
if name is not None and (
    not isinstance(name, str)
    or pathlib.Path(name).name != name
    or not re.fullmatch(r"homepilot-\d{8}T\d{6}Z\.db", name)
):
    print("Scheduled backup: STATUS_INVALID")
    raise SystemExit(1)
size = value.get("backup_size_bytes")
if size is not None and (not isinstance(size, int) or size < 0):
    print("Scheduled backup: STATUS_INVALID")
    raise SystemExit(1)
digest = value.get("backup_sha256")
if digest is not None and (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
    print("Scheduled backup: STATUS_INVALID")
    raise SystemExit(1)
exit_code = value.get("exit_code")
if not isinstance(exit_code, int) or not 0 <= exit_code <= 255:
    print("Scheduled backup: STATUS_INVALID")
    raise SystemExit(1)
if status == "SUCCEEDED" and (
    not value.get("started_at_utc")
    or not value.get("finished_at_utc")
    or not name
    or size is None
    or not digest
    or exit_code != 0
):
    print("Scheduled backup: STATUS_INVALID")
    raise SystemExit(1)
if status == "RUNNING" and (not value.get("started_at_utc") or value.get("finished_at_utc")):
    print("Scheduled backup: STATUS_INVALID")
    raise SystemExit(1)
if status in {"FAILED", "SKIPPED_LOCKED"} and exit_code == 0:
    print("Scheduled backup: STATUS_INVALID")
    raise SystemExit(1)
if stale:
    status = "STALE"
print(f"Scheduled backup: {status}")
print(f"Started (UTC): {value.get('started_at_utc') or 'unknown'}")
print(f"Finished (UTC): {value.get('finished_at_utc') or 'in progress'}")
if name:
    print(f"Backup: {name}")
if size is not None:
    print(f"Verified backup size (bytes): {size}")
if digest:
    print(f"Verified backup SHA-256: {digest}")
if status in {"FAILED", "SKIPPED_LOCKED"}:
    print(f"Exit code: {value.get('exit_code', 'unknown')}")
    raise SystemExit(1)
if status == "STALE":
    print("Backup schedule requires attention: the latest run exceeded its freshness limit.")
    raise SystemExit(1)
PY
