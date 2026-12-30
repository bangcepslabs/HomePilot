#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install
umask 077
install -d -m 0700 "$HP_ROOT/backups"
status_file="$HP_ROOT/backups/.last-scheduled-run.json"
started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
backup_file=""
run_status="RUNNING"
write_status() {
  local exit_code="${1:-0}"
  local finished_at
  finished_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  [[ "$exit_code" -eq 0 || "$run_status" == "SKIPPED_LOCKED" ]] || run_status="FAILED"
  python3 - "$status_file" "$run_status" "$started_at" "$finished_at" "$backup_file" "$exit_code" <<'PY'
import hashlib
import json
import os
import pathlib
import sys
import tempfile

destination = pathlib.Path(sys.argv[1])
status, started, finished, backup_name, exit_code = sys.argv[2:]
backup_path = destination.parent / backup_name if backup_name else None
size = backup_path.stat().st_size if status == "SUCCEEDED" and backup_path and backup_path.is_file() else None
digest = None
if size is not None:
    hasher = hashlib.sha256()
    with backup_path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    digest = hasher.hexdigest()
payload = {
    "schema_version": 1,
    "status": status,
    "started_at_utc": started,
    "finished_at_utc": None if status == "RUNNING" else finished,
    "backup_name": backup_name or None,
    "backup_size_bytes": size,
    "backup_sha256": digest,
    "exit_code": int(exit_code),
}
destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
fd, temporary = tempfile.mkstemp(prefix=".last-scheduled-run.", dir=destination.parent)
try:
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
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
  if ! write_status "$exit_code"; then
    [[ "$exit_code" -ne 0 ]] || exit_code=1
    echo "Unable to persist scheduled backup status." >&2
  fi
  exit "$exit_code"
}
trap finish EXIT
exec {backup_lock_fd}>"$HP_ROOT/backups/.scheduled-backup.lock"
if ! flock -n "$backup_lock_fd"; then
  run_status="SKIPPED_LOCKED"
  write_status 75
  trap - EXIT
  echo "Another scheduled HomePilot backup is already running." >&2
  exit 75
fi
write_status 0
backup_file="homepilot-$(date -u +%Y%m%dT%H%M%SZ).db"
"$SCRIPT_DIR/backup.sh" "$HP_ROOT/backups/$backup_file" --yes
"$SCRIPT_DIR/backup-retention.sh" --apply
run_status="SUCCEEDED"
