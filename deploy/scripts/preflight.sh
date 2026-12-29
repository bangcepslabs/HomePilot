#!/usr/bin/env bash
set -Eeuo pipefail
INSTALL_DIR="${HOMEPILOT_INSTALL_DIR:-/opt/HomePilot}"
ENV_FILE="${HOMEPILOT_ENV_FILE:-$INSTALL_DIR/.env.production}"
PORT="${HOMEPILOT_HOST_PORT:-8094}"
if [[ -f "$ENV_FILE" && -z "${HOMEPILOT_HOST_PORT:-}" ]]; then
  configured_port="$(sed -n 's/^HOMEPILOT_HOST_PORT=//p' "$ENV_FILE" | tail -n 1)"
  if [[ -n "$configured_port" ]]; then PORT="$configured_port"; fi
fi
fail=0
ok() { printf 'OK   %s\n' "$1"; }
warn() { printf 'WARN %s\n' "$1"; }
bad() { printf 'FAIL %s\n' "$1"; fail=1; }

if [[ "$(uname -s)" == Linux ]]; then
  ok "Linux"
else
  bad "Linux is required"
fi
if [[ -r /etc/os-release ]]; then
  . /etc/os-release
  if [[ "${ID:-}" == ubuntu ]]; then
    ok "Ubuntu ${VERSION_ID:-unknown}"
  else
    bad "Ubuntu is required (found ${ID:-unknown})"
  fi
else
  bad "Cannot read /etc/os-release"
fi
arch="$(uname -m)"
if [[ "$arch" == x86_64 || "$arch" == aarch64 ]]; then
  ok "CPU architecture $arch"
else
  bad "Unsupported architecture $arch"
fi
if command -v nproc >/dev/null; then
  ok "Logical CPUs: $(nproc)"
else
  warn "nproc unavailable"
fi
if [[ -r /proc/meminfo ]]; then
  awk '/MemAvailable:/ {printf "OK   Available RAM: %.2f GiB\n", $2/1048576}' /proc/meminfo
else
  warn "Available RAM unavailable"
fi
df -h "$(dirname "$INSTALL_DIR")" 2>/dev/null | tail -n 1 | awk '{print "OK   Install filesystem free: " $4}' || warn "Disk availability unavailable"

if command -v docker >/dev/null; then
  if docker --version && docker compose version; then ok "Docker and Compose versions are available"; else bad "Docker Compose v2 is required"; fi
  if docker info >/dev/null 2>&1; then
    ok "Docker daemon is reachable (read-only query)"
  else
    bad "Docker daemon is not reachable"
  fi
else
  bad "Docker is unavailable to this user"
fi
for utility in curl python3 stat; do
  if command -v "$utility" >/dev/null; then
    ok "$utility available"
  else
    bad "$utility is required"
  fi
done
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
    if [[ "$port_owned" == 1 ]]; then
      ok "Port $PORT is used by the existing HomePilot project"
    else
      bad "TCP port $PORT is already listening outside the HomePilot project"
    fi
  else
    ok "TCP port $PORT is not listening"
  fi
else
  warn "ss unavailable; port collision cannot be checked"
fi

if [[ -e "$INSTALL_DIR" ]]; then
  if [[ -d "$INSTALL_DIR" && -r "$INSTALL_DIR" ]]; then
    ok "Install path readable"
  else
    bad "Install path is not a readable directory"
  fi
  if [[ -w "$INSTALL_DIR" ]]; then
    ok "Install path writable for current user"
  else
    bad "Install path is not writable for current user"
  fi
  if [[ -f "$INSTALL_DIR/deploy/compose.yaml" ]]; then
    ok "Existing HomePilot deployment marker found"
  else
    warn "Directory exists without HomePilot marker"
  fi
else
  if [[ -w "$(dirname "$INSTALL_DIR")" ]]; then
    ok "Install parent writable"
  else
    bad "Install parent is not writable"
  fi
fi

if [[ -f "$ENV_FILE" ]]; then
  mode="$(stat -c '%a' "$ENV_FILE" 2>/dev/null || true)"
  if [[ "$mode" == 600 || "$mode" == 400 ]]; then
    ok "Environment file mode is private"
  else
    bad "Environment file mode must be 0600 or 0400"
  fi
  image="$(sed -n 's/^HOMEPILOT_IMAGE=//p' "$ENV_FILE" | tail -n 1)"
  if [[ "$image" =~ ^[^[:space:]]+@sha256:[a-fA-F0-9]{64}$ ]]; then
    ok "Image reference is digest-pinned"
  else
    bad "HOMEPILOT_IMAGE must be name@sha256:<64 hex>"
  fi
  if grep -qx 'HOMEPILOT_COMPOSE_PROJECT=homepilot' "$ENV_FILE"; then
    ok "Dedicated Compose project configured"
  else
    bad "HOMEPILOT_COMPOSE_PROJECT must be homepilot"
  fi
  for key in HOMEPILOT_HOST_PORT HOMEPILOT_VOLUME_NAME; do
    if grep -Eq "^${key}=.+$" "$ENV_FILE"; then
      ok "$key configured"
    else
      bad "$key missing or empty"
    fi
  done
  HOMEPILOT_VOLUME_NAME="$(sed -n 's/^HOMEPILOT_VOLUME_NAME=//p' "$ENV_FILE" | tail -n 1)"
  if [[ "$HOMEPILOT_VOLUME_NAME" == homepilot-* ]]; then
    ok "Dedicated volume name uses HomePilot prefix"
  else
    bad "Volume name must start with homepilot-"
  fi
  if [[ "$PORT" =~ ^[0-9]+$ ]] && (( PORT >= 1 && PORT <= 65535 )); then
    ok "Host port is in range"
  else
    bad "Host port must be between 1 and 65535"
  fi
  if grep -Eiq '^HOMEPILOT_(AI_CODEX_ENABLED|EXTERNAL_NOTIFICATIONS_ENABLED|RECOVERY_AUTOMATIC_ENABLED)=true$' "$ENV_FILE"; then bad "Unsafe optional operation is enabled in environment"; fi
else
  bad "Environment file missing: $ENV_FILE"
fi

if [[ -f "$INSTALL_DIR/deploy/compose.yaml" && -f "$ENV_FILE" ]] && command -v docker >/dev/null; then
  if docker compose --project-name homepilot --env-file "$ENV_FILE" -f "$INSTALL_DIR/deploy/compose.yaml" config --quiet; then ok "Production Compose and environment configuration valid"; else bad "Production Compose or environment configuration invalid"; fi
fi

if command -v docker >/dev/null; then
  if docker ps --format '{{.Names}} {{.Ports}}' 2>/dev/null | grep -Eq "127\.0\.0\.1:$PORT->|0\.0\.0\.0:$PORT->|:::${PORT}->"; then
    if [[ "$port_owned" == 1 ]]; then
      ok "Port $PORT is used by the existing HomePilot project"
    else
      bad "A running container outside the HomePilot project publishes the selected port"
    fi
  else
    ok "No running container publishes the selected port"
  fi
  if docker ps -a --filter "label=com.docker.compose.project=homepilot" --format '{{.Names}}' 2>/dev/null | grep -q .; then warn "HomePilot project containers already exist; review before modifying"; else ok "No existing HomePilot Compose container detected"; fi
fi

if [[ -n "${HOMEPILOT_VOLUME_NAME:-}" ]] && command -v docker >/dev/null && docker volume inspect "$HOMEPILOT_VOLUME_NAME" >/dev/null 2>&1; then
  labels="$(docker volume inspect -f '{{ index .Labels "com.docker.compose.project" }}' "$HOMEPILOT_VOLUME_NAME" 2>/dev/null || true)"
  if [[ "$labels" == homepilot ]]; then warn "Dedicated HomePilot data volume exists; update.sh checks DB migration on a disposable backup copy"; else bad "Named volume exists without the HomePilot ownership label"; fi
else ok "Dedicated HomePilot data volume does not yet exist"; fi
if command -v docker >/dev/null && docker network inspect homepilot_private >/dev/null 2>&1; then
  labels="$(docker network inspect -f '{{ index .Labels "com.docker.compose.project" }}' homepilot_private 2>/dev/null || true)"
  if [[ "$labels" == homepilot ]]; then
    warn "Dedicated HomePilot network already exists"
  else
    bad "Network name is already owned by another or unidentified project"
  fi
fi

(( fail == 0 )) || exit 1
echo "Preflight completed. It did not change files, containers, networks, volumes, or settings."
