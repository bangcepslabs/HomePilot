#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install
chmod 0700 "$HP_STATE_DIR"
previous="$HP_STATE_DIR/previous-image"
[[ -s "$previous" ]] || { echo "No previous image reference recorded" >&2; exit 1; }
previous_config="$HP_STATE_DIR/previous.env.production"
[[ -s "$previous_config" ]] || { echo "No previous configuration snapshot recorded" >&2; exit 1; }
image="$(cat "$previous")"
current="$(cat "$HP_STATE_DIR/current-image" 2>/dev/null || true)"
[[ "$image" =~ ^[^[:space:]]+@sha256:[a-fA-F0-9]{64}$ ]] || { echo "Previous image reference is not digest-pinned" >&2; exit 1; }
echo "This restores the previous image and complete environment file. It does not restore or overwrite the database."
echo "The operator must confirm schema compatibility and review the restored environment settings."
hp_confirm "${1:-}" "Rollback image and configuration to the previous release?" || exit 1
tmp="$HP_ENV_FILE.tmp.$$"
current_config="$HP_STATE_DIR/rollback-current.env.production.tmp.$$"
cp -- "$HP_ENV_FILE" "$current_config"
chmod 0600 "$current_config"
trap 'rm -f -- "$tmp" "$current_config"' EXIT
cp -- "$previous_config" "$tmp"
chmod 0600 "$tmp"
mv -- "$tmp" "$HP_ENV_FILE"
if ! hp_compose up -d app || ! hp_wait_ready; then
  mv -- "$current_config" "$HP_ENV_FILE"
  echo "Rollback readiness failed; prior current configuration was restored for operator review." >&2
  exit 1
fi
cp -- "$current_config" "$previous_config"
rm -f -- "$current_config"
if [[ -n "$current" ]]; then printf '%s\n' "$current" > "$previous"; chmod 0600 "$previous"; fi
printf '%s\n' "$image" > "$HP_STATE_DIR/current-image"
chmod 0600 "$HP_STATE_DIR/current-image"
echo "Previous image selected; database retained and no new backup attempted. Keep the pre-update backup for recovery."
