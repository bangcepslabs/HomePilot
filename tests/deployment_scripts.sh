#!/usr/bin/env bash
set -Eeuo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/install"
cat > "$tmp/bin/docker" <<'SH'
#!/usr/bin/env bash
case "$*" in
  "--version") echo "Docker version 27.0.0, build test" ;;
  "compose version") echo "Docker Compose version v2.29.0" ;;
  "compose --project-name "*) ;;
  "info") ;;
  "ps --format "*|"ps -q --filter "*|"ps -a --filter "*) ;;
  "volume inspect "*|"network inspect "*) exit 1 ;;
  *) echo "unexpected docker invocation in read-only preflight test" >&2; exit 2 ;;
esac
SH
chmod +x "$tmp/bin/docker"
cp "$repo/deploy/.env.production.example" "$tmp/install/.env.production"
sed -i 's#ghcr.io/OWNER/homepilot@sha256:REPLACE_WITH_64_HEX_DIGEST#ghcr.io/example/homepilot@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#' "$tmp/install/.env.production"
chmod 0600 "$tmp/install/.env.production"
before="$(sha256sum "$tmp/install/.env.production")"
PATH="$tmp/bin:$PATH" HOMEPILOT_INSTALL_DIR="$tmp/install" HOMEPILOT_ENV_FILE="$tmp/install/.env.production" "$repo/deploy/scripts/preflight.sh"
after="$(sha256sum "$tmp/install/.env.production")"
[[ "$before" == "$after" ]] || { echo "Preflight changed the environment file" >&2; exit 1; }
sed -i 's#@sha256:[a-f]*#@latest#' "$tmp/install/.env.production"
if PATH="$tmp/bin:$PATH" HOMEPILOT_INSTALL_DIR="$tmp/install" HOMEPILOT_ENV_FILE="$tmp/install/.env.production" "$repo/deploy/scripts/preflight.sh" >/dev/null 2>&1; then
  echo "Preflight accepted a mutable image tag" >&2; exit 1
fi
echo "Deployment script preflight safety checks passed."
