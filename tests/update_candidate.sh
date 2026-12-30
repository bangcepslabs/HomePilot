#!/usr/bin/env bash
set -Eeuo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
install_dir="$tmp/install"
mkdir -p "$install_dir/.state" "$install_dir/deploy" "$tmp/bin"
cp "$repo/deploy/compose.yaml" "$install_dir/deploy/compose.yaml"
cp "$repo/deploy/.env.production.example" "$install_dir/.env.production"
sed -i 's#ghcr.io/OWNER/homepilot@sha256:REPLACE_WITH_64_HEX_DIGEST#ghcr.io/example/homepilot@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#' "$install_dir/.env.production"
printf '%s\n' 'ghcr.io/example/homepilot@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' > "$install_dir/.state/current-image"
cat > "$tmp/bin/docker" <<'SH'
#!/usr/bin/env bash
case "$*" in
  "compose version") echo "Docker Compose version v2.29.0" ;;
  "manifest inspect ghcr.io/example/homepilot@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb") echo '{"schemaVersion":2}' ;;
  *) echo "unexpected Docker invocation" >&2; exit 2 ;;
esac
SH
chmod +x "$tmp/bin/docker"
candidate='ghcr.io/example/homepilot@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'
before_env="$(sha256sum "$install_dir/.env.production")"
before_current="$(sha256sum "$install_dir/.state/current-image")"
PATH="$tmp/bin:$PATH" HOMEPILOT_INSTALL_DIR="$install_dir" "$repo/deploy/scripts/update-candidate.sh" "$candidate" > "$tmp/result.txt"
grep -q 'did not pull or deploy' "$tmp/result.txt"
[[ "$before_env" == "$(sha256sum "$install_dir/.env.production")" ]]
[[ "$before_current" == "$(sha256sum "$install_dir/.state/current-image")" ]]

if PATH="$tmp/bin:$PATH" HOMEPILOT_INSTALL_DIR="$install_dir" \
  "$repo/deploy/scripts/update-candidate.sh" 'ghcr.io/example/homepilot:latest' >/dev/null 2>&1; then
  echo "Mutable image tag was accepted" >&2
  exit 1
fi
echo "Update candidate digest, registry-read-only, and no-change checks passed."
