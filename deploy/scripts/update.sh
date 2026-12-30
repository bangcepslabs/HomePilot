#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install
"$SCRIPT_DIR/preflight.sh"
new_image="$(hp_image)"
[[ "$new_image" =~ ^[^[:space:]]+@sha256:[a-fA-F0-9]{64}$ ]] || { echo "Update image must be digest-pinned" >&2; exit 1; }
old_image="$(cat "$HP_STATE_DIR/current-image" 2>/dev/null || true)"
[[ -n "$old_image" ]] || { echo "No recorded current image; refusing an untracked update" >&2; exit 1; }
[[ "$new_image" != "$old_image" ]] || { echo "Configured image matches the installed image"; exit 0; }
backup="$HP_ROOT/backups/pre-update-$(date -u +%Y%m%dT%H%M%SZ).db"
"$SCRIPT_DIR/backup.sh" "$backup" --yes
install -d -m 0700 "$HP_STATE_DIR"
install -d -m 0755 "$HP_ROOT/automation-status"
install -d -m 0700 "$HP_ROOT/reports"
chmod 0700 "$HP_STATE_DIR"
config_tmp="$HP_STATE_DIR/previous.env.production.tmp.$$"
awk -v image="$old_image" 'BEGIN {done=0} /^HOMEPILOT_IMAGE=/ {if (!done) print "HOMEPILOT_IMAGE=" image; done=1; next} {print} END {if (!done) print "HOMEPILOT_IMAGE=" image}' "$HP_ENV_FILE" > "$config_tmp"
chmod 0600 "$config_tmp"
mv -- "$config_tmp" "$HP_STATE_DIR/previous.env.production"
hp_compose pull app
check_dir="$(mktemp -d)"
trap 'rm -rf -- "$check_dir"' EXIT
chmod 0777 "$check_dir"
python3 - "$backup" "$check_dir/homepilot.db" <<'PY'
import shutil, sys
shutil.copyfile(sys.argv[1], sys.argv[2])
PY
chmod 0666 "$check_dir/homepilot.db"
docker run --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m \
  -e HOMEPILOT_DATABASE_URL=sqlite:////data/homepilot.db -v "$check_dir:/data" "$new_image" \
  python -c 'from alembic.config import Config; from alembic import command; c=Config("/app/alembic.ini"); c.set_main_option("script_location","/app/alembic"); c.set_main_option("sqlalchemy.url","sqlite:////data/homepilot.db"); command.upgrade(c,"head")'
printf '%s\n' "$old_image" > "$HP_STATE_DIR/previous-image"
chmod 0600 "$HP_STATE_DIR/previous-image"
hp_compose up -d app
hp_wait_ready
printf '%s\n' "$new_image" > "$HP_STATE_DIR/current-image"
chmod 0600 "$HP_STATE_DIR/current-image"
echo "Update started. Pre-update backup: $backup"
echo "Migration compatibility was checked against a disposable copy; monitor readiness with status.sh."
