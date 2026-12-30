#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install
umask 077
install -d -m 0700 "$HP_ROOT/backups"
exec {backup_lock_fd}>"$HP_ROOT/backups/.scheduled-backup.lock"
if ! flock -n "$backup_lock_fd"; then
  echo "Another scheduled HomePilot backup is already running." >&2
  exit 75
fi
"$SCRIPT_DIR/backup.sh"
"$SCRIPT_DIR/backup-retention.sh" --apply
