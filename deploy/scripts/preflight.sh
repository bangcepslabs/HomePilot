#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${HOMEPILOT_INSTALL_DIR:-/opt/HomePilot}"
ENV_FILE="${HOMEPILOT_ENV_FILE:-$INSTALL_DIR/.env.production}"
PORT="${HOMEPILOT_HOST_PORT:-8094}"
fail=0
ok() { printf 'OK   %s\n' "$1"; }
warn() { printf 'WARN %s\n' "$1"; }
bad() { printf 'FAIL %s\n' "$1"; fail=1; }

[[ "$(uname -s)" == Linux ]] && ok "Linux" || bad "Linux is required"
if [[ -r /etc/os-release ]]; then . /etc/os-release; [[ "${ID:-}" == ubuntu ]] && ok "Ubuntu ${VERSION_ID:-unknown}" || bad "Ubuntu is required (found ${ID:-unknown})"; else bad "Cannot read /etc/os-release"; fi
arch="$(uname -m)"
[[ "$arch" == x86_64 || "$arch" == aarch64 ]] && ok "CPU architecture $arch" || bad "Unsupported architecture $arch"
command -v nproc >/dev/null && ok "Logical CPUs: $(nproc)" || warn "nproc unavailable"
if [[ -r /proc/meminfo ]]; then awk '/MemAvailable:/ {printf "OK   Available RAM: %.2f GiB\n", $2/1048576}' /proc/meminfo; else warn "Available RAM unavailable"; fi
df -h "$(dirname "$INSTALL_DIR")" 2>/dev/null | tail -n 1 | awk '{print "OK   Install filesystem free: " $4}' || warn "Disk availability unavailable"

if command -v docker >/dev/null; then
  if docker --version && docker compose version; then ok "Docker and Compose versions are available"; else bad "Docker Compose v2 is required"; fi
  docker info >/dev/null 2>&1 && ok "Docker daemon is reachable (read-only query)" || bad "Docker daemon is not reachable"
else bad "Docker is unavailable to this user"; fi
for utility in curl python3 stat; do command -v "$utility" >/dev/null && ok "$utility available" || bad "$utility is required"; done
port_owned=0
if command -v docker >/dev/null; then
  mapfile -t container_ids < <(docker ps -q --filter "publish=$PORT" 2>/dev/null || true)
  for id in "${container_ids[@]}"; do
    project="$(docker inspect -f '{{ index .Config.Labels "com.docker.compose.project" }}' "$id" 2>/dev/null || true)"
    if [[ "$project" == homepilot ]]; then port_owned=1; fi
  done
fi
if command -v ss >/dev/null; then
  if ss -H -ltn "sport = :$PORT" | grep -q .; then
    [[ "$port_owned" == 1 ]] && ok "Port $PORT is used by the existing HomePilot project" || bad "TCP port $PORT is already listening outside the HomePilot project"
  else ok "TCP port $PORT is not listening"; fi
else warn "ss unavailable; port collision cannot be checked"; fi

if [[ -e "$INSTALL_DIR" ]]; then
  [[ -d "$INSTALL_DIR" && -r "$INSTALL_DIR" ]] && ok "Install path readable" || bad "Install path is not a readable directory"
  [[ -w "$INSTALL_DIR" ]] && ok "Install path writable for current user" || bad "Install path is not writable for current user"
  [[ -f "$INSTALL_DIR/deploy/compose.yaml" ]] && ok "Existing HomePilot deployment marker found" || warn "Directory exists without HomePilot marker"
else
  [[ -w "$(dirname "$INSTALL_DIR")" ]] && ok "Install parent writable" || bad "Install parent is not writable"
fi

if [[ -f "$ENV_FILE" ]]; then
  PORT="$(sed -n 's/^HOMEPILOT_HOST_PORT=//p' "$ENV_FILE" | tail -n 1)"
  mode="$(stat -c '%a' "$ENV_FILE" 2>/dev/null || true)"
  [[ "$mode" == 600 || "$mode" == 400 ]] && ok "Environment file mode is private" || bad "Environment file mode must be 0600 or 0400"
  image="$(sed -n 's/^HOMEPILOT_IMAGE=//p' "$ENV_FILE" | tail -n 1)"
  [[ "$image" =~ ^[^[:space:]]+@sha256:[a-fA-F0-9]{64}$ ]] && ok "Image reference is digest-pinned" || bad "HOMEPILOT_IMAGE must be name@sha256:<64 hex>"
  grep -qx 'HOMEPILOT_COMPOSE_PROJECT=homepilot' "$ENV_FILE" && ok "Dedicated Compose project configured" || bad "HOMEPILOT_COMPOSE_PROJECT must be homepilot"
  for key in HOMEPILOT_HOST_PORT HOMEPILOT_VOLUME_NAME; do grep -Eq "^${key}=.+$" "$ENV_FILE" && ok "$key configured" || bad "$key missing or empty"; done
  HOMEPILOT_VOLUME_NAME="$(sed -n 's/^HOMEPILOT_VOLUME_NAME=//p' "$ENV_FILE" | tail -n 1)"
  [[ "$HOMEPILOT_VOLUME_NAME" == homepilot-* ]] && ok "Dedicated volume name uses HomePilot prefix" || bad "Volume name must start with homepilot-"
  [[ "$PORT" =~ ^[0-9]+$ ]] && (( PORT >= 1 && PORT <= 65535 )) && ok "Host port is in range" || bad "Host port must be between 1 and 65535"
  if grep -Eiq '^HOMEPILOT_(AI_CODEX_ENABLED|EXTERNAL_NOTIFICATIONS_ENABLED|RECOVERY_AUTOMATIC_ENABLED)=true$' "$ENV_FILE"; then bad "Unsafe optional operation is enabled in environment"; fi
else bad "Environment file missing: $ENV_FILE"; fi

if [[ -f "$INSTALL_DIR/deploy/compose.yaml" && -f "$ENV_FILE" ]] && command -v docker >/dev/null; then
  if docker compose --project-name homepilot --env-file "$ENV_FILE" -f "$INSTALL_DIR/deploy/compose.yaml" config --quiet; then ok "Production Compose and environment configuration valid"; else bad "Production Compose or environment configuration invalid"; fi
fi

if command -v docker >/dev/null; then
  if docker ps --format '{{.Names}} {{.Ports}}' 2>/dev/null | grep -Eq "127\.0\.0\.1:$PORT->|0\.0\.0\.0:$PORT->|:::${PORT}->"; then bad "A running container publishes the selected port"; else ok "No running container publishes the selected port"; fi
  if docker ps -a --filter "label=com.docker.compose.project=homepilot" --format '{{.Names}}' 2>/dev/null | grep -q .; then warn "HomePilot project containers already exist; review before modifying"; else ok "No existing HomePilot Compose container detected"; fi
fi

if [[ -n "${HOMEPILOT_VOLUME_NAME:-}" ]] && command -v docker >/dev/null && docker volume inspect "$HOMEPILOT_VOLUME_NAME" >/dev/null 2>&1; then
  labels="$(docker volume inspect -f '{{ index .Labels "com.docker.compose.project" }}' "$HOMEPILOT_VOLUME_NAME" 2>/dev/null || true)"
  if [[ "$labels" == homepilot ]]; then warn "Dedicated HomePilot data volume exists; update.sh checks DB migration on a disposable backup copy"; else bad "Named volume exists without the HomePilot ownership label"; fi
else ok "Dedicated HomePilot data volume does not yet exist"; fi
if command -v docker >/dev/null && docker network inspect homepilot_private >/dev/null 2>&1; then
  labels="$(docker network inspect -f '{{ index .Labels "com.docker.compose.project" }}' homepilot_private 2>/dev/null || true)"
  [[ "$labels" == homepilot ]] && warn "Dedicated HomePilot network already exists" || bad "Network name is already owned by another or unidentified project"
fi

(( fail == 0 )) || exit 1
echo "Preflight completed. It did not change files, containers, networks, volumes, or settings."
