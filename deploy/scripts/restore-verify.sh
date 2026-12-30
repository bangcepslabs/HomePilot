#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install

umask 077
backup_dir="$HP_ROOT/backups"
status_file="$HP_ROOT/automation-status/restore-verification.json"
install -d -m 0700 "$backup_dir"
install -d -m 0755 "$(dirname "$status_file")"

exec {lock_fd}>"$backup_dir/.restore-verification.lock"
if ! flock -n "$lock_fd"; then
  echo "Another isolated restore verification is already running." >&2
  exit 75
fi

started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
finished_at=""
run_status="RUNNING"
error_code=""
backup_size=""
scratch=""

write_status() {
  local completed="$1"
  python3 - "$status_file" "$run_status" "$started_at" "$completed" "$backup_size" "$error_code" <<'PY'
import json
import os
import sys
import tempfile
from pathlib import Path

destination = Path(sys.argv[1])
status, started, finished, raw_size, error = sys.argv[2:]
size = int(raw_size) if raw_size else None
payload = {
    "schema_version": 1,
    "status": status,
    "started_at_utc": started,
    "finished_at_utc": finished or None,
    "backup_size_bytes": size,
    "error_code": error or None,
}
fd, temporary = tempfile.mkstemp(prefix=".restore-verification.", dir=destination.parent)
try:
    os.fchmod(fd, 0o644)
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
  if [[ "$exit_code" -eq 0 ]]; then
    run_status="SUCCEEDED"
  elif [[ "$run_status" == "RUNNING" ]]; then
    run_status="FAILED"
    [[ -n "$error_code" ]] || error_code="RESTORE_CHECK_FAILED"
  fi
  finished_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  if ! write_status "$finished_at"; then
    echo "Unable to persist isolated restore verification status." >&2
    [[ "$exit_code" -ne 0 ]] || exit_code=1
  fi
  if [[ -n "$scratch" && -d "$scratch" ]]; then
    rm -rf -- "$scratch"
  fi
  exit "$exit_code"
}
trap finish EXIT

backup=""
while IFS= read -r candidate; do
  [[ -n "$candidate" && -f "$candidate" && ! -L "$candidate" ]] || continue
  [[ "$(basename -- "$candidate")" =~ ^homepilot-[0-9]{8}T[0-9]{6}Z\.db$ ]] || continue
  if [[ -z "$backup" || "$candidate" -nt "$backup" ]]; then backup="$candidate"; fi
done < <(find "$backup_dir" -maxdepth 1 -type f -name 'homepilot-????????T??????Z.db' -print)
if [[ -z "$backup" ]]; then
  error_code="NO_VERIFIED_BACKUP"
  echo "No eligible HomePilot backup is available for isolated verification." >&2
  exit 1
fi

backup_size="$(stat -c '%s' -- "$backup")"
available_kib="$(df -Pk "$backup_dir" | awk 'NR == 2 { print $4 }')"
required_kib=$(( (backup_size * 4 + 16777216 + 1023) / 1024 ))
if [[ ! "$available_kib" =~ ^[0-9]+$ ]] || (( available_kib < required_kib )); then
  error_code="INSUFFICIENT_SCRATCH_SPACE"
  echo "Insufficient free space for an isolated restore verification copy." >&2
  exit 1
fi

image="$(hp_image)"
if [[ ! "$image" =~ @sha256:[a-f0-9]{64}$ ]]; then
  error_code="IMAGE_NOT_DIGEST_PINNED"
  echo "The configured HomePilot image is not digest pinned." >&2
  exit 1
fi

scratch="$(mktemp -d "$backup_dir/.restore-check.XXXXXXXX")"
chmod 0700 "$scratch"
install -m 0400 -- "$backup" "$scratch/input.db"
if ! cmp -s -- "$backup" "$scratch/input.db"; then
  error_code="BACKUP_COPY_MISMATCH"
  echo "Isolated backup copy verification failed." >&2
  exit 1
fi
install -m 0700 -d "$scratch/work"
scratch_uid_gid="$(stat -c '%u:%g' -- "$scratch")"
write_status ""

if ! timeout --signal=TERM --kill-after=10s 180s docker run --rm \
  --network none --read-only --cap-drop ALL --security-opt no-new-privileges:true \
  --pids-limit 64 --memory 512m --cpus 1.0 --user "$scratch_uid_gid" --workdir /app \
  --tmpfs /tmp:rw,noexec,nosuid,size=16m \
  --mount "type=bind,src=$scratch/input.db,dst=/restore-input.db,readonly" \
  --mount "type=bind,src=$scratch/work,dst=/restore-work" \
  --env HOMEPILOT_DATABASE_URL=sqlite:////restore-work/restored.db \
  "$image" sh -c '
    set -eu
    printf COPY_BACKUP > /restore-work/verification-stage
    if [ ! -f /restore-input.db ] || [ ! -r /restore-input.db ]; then printf INPUT_NOT_READABLE > /restore-work/verification-stage; exit 1; fi
    cp /restore-input.db /restore-work/restored.db
    printf INPUT_INTEGRITY > /restore-work/verification-stage
    python -c '\''import pathlib, sqlite3; marker=pathlib.Path("/restore-work/verification-stage");
try:
 db=sqlite3.connect("/restore-work/restored.db", timeout=30); result=db.execute("PRAGMA integrity_check").fetchone()[0]; db.close()
except sqlite3.Error as exc:
 names={"SQLITE_CANTOPEN":"INPUT_SQLITE_CANTOPEN", "SQLITE_NOTADB":"INPUT_SQLITE_NOTADB", "SQLITE_CORRUPT":"INPUT_SQLITE_CORRUPT", "SQLITE_READONLY":"INPUT_SQLITE_READONLY", "SQLITE_IOERR":"INPUT_SQLITE_IOERR", "SQLITE_BUSY":"INPUT_SQLITE_BUSY"}
 marker.write_text(names.get(getattr(exc, "sqlite_errorname", ""), "INPUT_SQLITE_OTHER")); raise
if result != "ok": marker.write_text("INPUT_INTEGRITY_MISMATCH"); raise SystemExit(2)'\''
    printf ALEMBIC_MIGRATION > /restore-work/verification-stage
    python -c '\''from alembic.config import Config; from alembic import command; config=Config("/app/alembic.ini"); config.set_main_option("sqlalchemy.url", "sqlite:////restore-work/restored.db"); command.upgrade(config, "head")'\''
    printf POST_MIGRATION_INTEGRITY > /restore-work/verification-stage
    python -c '\''import sqlite3; db=sqlite3.connect("file:/restore-work/restored.db", timeout=30); result=db.execute("PRAGMA integrity_check").fetchone()[0]; tables={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type=\"table\"")}; db.close(); assert result == "ok" and "alembic_version" in tables'\''
  ' >"$scratch/container.stdout" 2>"$scratch/container.stderr"; then
  case "$(cat "$scratch/work/verification-stage" 2>/dev/null || true)" in
    INPUT_INTEGRITY) error_code="INPUT_INTEGRITY_FAILED" ;;
    INPUT_NOT_READABLE) error_code="INPUT_NOT_READABLE" ;;
    INPUT_SQLITE_ERROR) error_code="INPUT_SQLITE_ERROR" ;;
    INPUT_SQLITE_CANTOPEN) error_code="INPUT_SQLITE_CANTOPEN" ;;
    INPUT_SQLITE_NOTADB) error_code="INPUT_SQLITE_NOTADB" ;;
    INPUT_SQLITE_CORRUPT) error_code="INPUT_SQLITE_CORRUPT" ;;
    INPUT_SQLITE_READONLY) error_code="INPUT_SQLITE_READONLY" ;;
    INPUT_SQLITE_IOERR) error_code="INPUT_SQLITE_IOERR" ;;
    INPUT_SQLITE_BUSY) error_code="INPUT_SQLITE_BUSY" ;;
    INPUT_SQLITE_OTHER) error_code="INPUT_SQLITE_OTHER" ;;
    INPUT_INTEGRITY_MISMATCH) error_code="INPUT_INTEGRITY_MISMATCH" ;;
    COPY_BACKUP) error_code="BACKUP_COPY_IN_CONTAINER_FAILED" ;;
    ALEMBIC_MIGRATION) error_code="MIGRATION_FAILED" ;;
    POST_MIGRATION_INTEGRITY) error_code="POST_MIGRATION_INTEGRITY_FAILED" ;;
    *) error_code="CONTAINER_START_FAILED" ;;
  esac
  echo "Isolated restore verification failed; inspect the administrator automation status." >&2
  exit 1
fi

echo "Isolated restore verification passed (SQLite integrity and Alembic head migration)."
