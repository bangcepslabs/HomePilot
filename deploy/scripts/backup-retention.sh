#!/usr/bin/env bash
set -Eeuo pipefail
HP_ROOT="${HOMEPILOT_INSTALL_DIR:-/opt/HomePilot}"
backup_dir="$HP_ROOT/backups"
retention_days="${HOMEPILOT_BACKUP_RETENTION_DAYS:-}"
mode="${1:---dry-run}"

[[ "$mode" == "--dry-run" || "$mode" == "--apply" ]] || {
  echo "Usage: backup-retention.sh [--dry-run|--apply]" >&2
  exit 2
}
[[ -d "$HP_ROOT" && ! -L "$HP_ROOT" ]] || { echo "Install directory is missing or is a symlink." >&2; exit 1; }
[[ -d "$backup_dir" && ! -L "$backup_dir" ]] || { echo "Backup directory is missing or is a symlink." >&2; exit 1; }
if [[ -z "$retention_days" && -f "$HP_ROOT/.env.production" ]]; then
  mapfile -t retention_values < <(awk -F= '$1 == "HOMEPILOT_BACKUP_RETENTION_DAYS" { print substr($0, index($0, "=") + 1) }' "$HP_ROOT/.env.production")
  ((${#retention_values[@]} <= 1)) || { echo "Duplicate backup retention settings are not allowed." >&2; exit 2; }
  retention_days="${retention_values[0]:-30}"
fi
retention_days="${retention_days:-30}"
[[ "$retention_days" =~ ^[1-9][0-9]{0,3}$ ]] || {
  echo "HOMEPILOT_BACKUP_RETENTION_DAYS must be an integer from 1 to 9999." >&2
  exit 2
}

python3 - "$backup_dir" "$retention_days" "$mode" <<'PY'
import os
import re
import sys
import time

directory, retention_text, mode = sys.argv[1:]
retention_days = int(retention_text)
cutoff = time.time() - retention_days * 86400
name_pattern = re.compile(r"homepilot-\d{8}T\d{6}Z\.db\Z")
count = 0
total_bytes = 0

with os.scandir(directory) as entries:
    for entry in entries:
        if not name_pattern.fullmatch(entry.name) or not entry.is_file(follow_symlinks=False):
            continue
        metadata = entry.stat(follow_symlinks=False)
        if metadata.st_mtime >= cutoff:
            continue
        count += 1
        total_bytes += metadata.st_size
        print(f"{mode[2:]}: {entry.name} ({metadata.st_size} bytes)")
        if mode == "--apply":
            os.unlink(entry.path)

print(f"expired_backups={count} bytes={total_bytes} mode={mode[2:]}")
PY
