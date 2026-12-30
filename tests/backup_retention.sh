#!/usr/bin/env bash
set -Eeuo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
install_dir="$tmp/install"
backup_dir="$install_dir/backups"
mkdir -p "$backup_dir"
old="$backup_dir/homepilot-20200101T000000Z.db"
recent="$backup_dir/homepilot-20261230T000000Z.db"
external="$tmp/external.db"
printf 'old-backup' > "$old"
printf 'recent-backup' > "$recent"
printf 'external-data' > "$external"
touch -d '31 days ago' "$old"
touch -d '1 day ago' "$recent"
printf 'HOMEPILOT_BACKUP_RETENTION_DAYS=30\n' > "$install_dir/.env.production"
ln -s "$external" "$backup_dir/homepilot-20190101T000000Z.db"

HOMEPILOT_INSTALL_DIR="$install_dir" "$repo/deploy/scripts/backup-retention.sh" --dry-run > "$tmp/dry-run.txt"
[[ -f "$old" && -f "$recent" && -L "$backup_dir/homepilot-20190101T000000Z.db" ]]
grep -q 'expired_backups=1' "$tmp/dry-run.txt"

HOMEPILOT_INSTALL_DIR="$install_dir" "$repo/deploy/scripts/backup-retention.sh" --apply > "$tmp/apply.txt"
[[ ! -e "$old" && -f "$recent" && -L "$backup_dir/homepilot-20190101T000000Z.db" ]]
[[ "$(cat "$external")" == 'external-data' ]]
grep -q 'expired_backups=1' "$tmp/apply.txt"

if HOMEPILOT_INSTALL_DIR="$install_dir" HOMEPILOT_BACKUP_RETENTION_DAYS=0 \
  "$repo/deploy/scripts/backup-retention.sh" --dry-run >/dev/null 2>&1; then
  echo "Invalid retention period was accepted" >&2
  exit 1
fi
if HOMEPILOT_INSTALL_DIR="$install_dir" HOMEPILOT_BACKUP_RETENTION_DAYS=60 \
  "$repo/deploy/scripts/backup-retention.sh" --dry-run | grep -q 'expired_backups=1'; then
  echo "Environment override did not take precedence over the install setting" >&2
  exit 1
fi
echo "Backup retention dry-run, exact-name, symlink, and apply checks passed."
