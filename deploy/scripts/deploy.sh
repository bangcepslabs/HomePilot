#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
INSTALL_DIR="${HOMEPILOT_INSTALL_DIR:-/opt/HomePilot}"
if [[ -f "$INSTALL_DIR/.state/current-image" ]]; then
  echo "A deployed HomePilot release is already recorded; use update.sh instead." >&2
  exit 1
fi
if command -v docker >/dev/null && docker ps -aq --filter label=com.docker.compose.project=homepilot | grep -q .; then
  echo "HomePilot project containers already exist; use update.sh after reviewing the installation." >&2
  exit 1
fi
if [[ -f "$INSTALL_DIR/.env.production" ]] && command -v docker >/dev/null; then
  existing_volume="$(sed -n 's/^HOMEPILOT_VOLUME_NAME=//p' "$INSTALL_DIR/.env.production" | tail -n 1)"
  if [[ -n "$existing_volume" ]] && docker volume inspect "$existing_volume" >/dev/null 2>&1; then
    echo "HomePilot data volume already exists; use update.sh to preserve it." >&2
    exit 1
  fi
fi
install -d -m 0750 "$INSTALL_DIR/deploy/scripts"
install -m 0644 "$SOURCE_ROOT/deploy/compose.yaml" "$INSTALL_DIR/deploy/compose.yaml"
for script in "$SOURCE_ROOT"/deploy/scripts/*.sh; do install -m 0750 "$script" "$INSTALL_DIR/deploy/scripts/$(basename "$script")"; done
if [[ ! -f "$INSTALL_DIR/.env.production" ]]; then
  env_tmp="$INSTALL_DIR/.env.production.tmp.$$"
  install -m 0600 "$SOURCE_ROOT/deploy/.env.production.example" "$env_tmp"
  if ln -- "$env_tmp" "$INSTALL_DIR/.env.production"; then rm -- "$env_tmp"; else rm -- "$env_tmp"; fi
  [[ -f "$INSTALL_DIR/.env.production" ]] || { echo "Could not create environment template safely" >&2; exit 1; }
  echo "Created $INSTALL_DIR/.env.production from the safe template. Set an immutable image digest, then rerun deploy.sh." >&2
  exit 2
fi
export HOMEPILOT_INSTALL_DIR="$INSTALL_DIR"
"$INSTALL_DIR/deploy/scripts/preflight.sh"
source "$INSTALL_DIR/deploy/scripts/common.sh"
if hp_compose ps --services --filter status=running 2>/dev/null | grep -q .; then echo "HomePilot is already running; use update.sh." >&2; exit 1; fi
if docker ps -aq --filter label=com.docker.compose.project=homepilot | grep -q . || [[ -f "$INSTALL_DIR/data/homepilot.db" ]]; then
  echo "Existing HomePilot containers or database found; refusing a fresh deploy. Preserve data and use update.sh after compatibility review." >&2
  exit 1
fi
volume_name="$(sed -n 's/^HOMEPILOT_VOLUME_NAME=//p' "$HP_ENV_FILE" | tail -n 1)"
if docker volume inspect "$volume_name" >/dev/null 2>&1; then
  echo "Existing HomePilot data volume found; refusing fresh deploy to protect its contents. Use update.sh after review." >&2
  exit 1
fi
image="$(hp_image)"
[[ "$image" =~ ^[^[:space:]]+@sha256:[a-fA-F0-9]{64}$ ]] || { echo "Set HOMEPILOT_IMAGE to an immutable digest" >&2; exit 1; }
hp_compose pull app
install -d -m 0700 "$HP_STATE_DIR"
chmod 0700 "$HP_STATE_DIR"
install -d -m 0755 "$INSTALL_DIR/automation-status"
install -d -m 0700 "$INSTALL_DIR/reports"
hp_compose up -d app
hp_wait_ready
printf '%s\n' "$image" > "$HP_STATE_DIR/current-image"
chmod 0600 "$HP_STATE_DIR/current-image"
echo "Deployment requested. Check status.sh, then bootstrap the first administrator interactively:"
echo "docker compose --project-name homepilot --env-file '$HP_ENV_FILE' -f '$HP_COMPOSE_FILE' exec app python -m homepilot.cli bootstrap-admin --username admin"
