#!/usr/bin/env bash
set -Eeuo pipefail
HP_ROOT="${HOMEPILOT_INSTALL_DIR:-/opt/HomePilot}"
HP_COMPOSE_FILE="$HP_ROOT/deploy/compose.yaml"
HP_ENV_FILE="$HP_ROOT/.env.production"
HP_PROJECT="homepilot"
HP_STATE_DIR="$HP_ROOT/.state"
export HP_STATE_DIR
hp_require_install() {
  [[ -d "$HP_ROOT" ]] || { echo "HomePilot is not installed at the configured path." >&2; return 1; }
  [[ -f "$HP_COMPOSE_FILE" && -f "$HP_ENV_FILE" ]] || { echo "Required Compose or environment file is missing." >&2; return 1; }
  command -v docker >/dev/null && docker compose version >/dev/null
}
hp_compose() { docker compose --project-name "$HP_PROJECT" --env-file "$HP_ENV_FILE" -f "$HP_COMPOSE_FILE" "$@"; }
hp_image() { sed -n 's/^HOMEPILOT_IMAGE=//p' "$HP_ENV_FILE" | tail -n 1; }
hp_wait_ready() {
  local port
  port="$(sed -n 's/^HOMEPILOT_HOST_PORT=//p' "$HP_ENV_FILE" | tail -n 1)"
  for _ in $(seq 1 60); do
    if curl --fail --silent --max-time 3 "http://127.0.0.1:${port}/ready" >/dev/null; then return 0; fi
    sleep 2
  done
  echo "HomePilot did not become ready within 120 seconds; inspect status and logs." >&2
  return 1
}
hp_confirm() {
  [[ "${1:-}" == "--yes" ]] && return 0
  [[ -t 0 ]] || { echo "Interactive confirmation required; pass --yes after reviewing." >&2; return 1; }
  read -r -p "$2 [y/N] " answer
  [[ "$answer" == y || "$answer" == Y ]]
}
