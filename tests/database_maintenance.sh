#!/usr/bin/env bash
set -Eeuo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
install_dir="$tmp/install"
mkdir -p "$install_dir/deploy" "$install_dir/.state" "$tmp/bin"
cp "$repo/deploy/compose.yaml" "$install_dir/deploy/compose.yaml"
cp "$repo/deploy/.env.production.example" "$install_dir/.env.production"
cat > "$tmp/bin/docker" <<'SH'
#!/usr/bin/env bash
if [[ "$1 $2" == "compose version" ]]; then
  echo "Docker Compose version v2.29.0"
elif [[ "$*" == *"ps --services --filter status=running"* ]]; then
  echo app
elif [[ "$*" == *"exec -T app python -c"* ]]; then
  printf '%s\n' "$*" >> "$HOMEPILOT_TEST_COMMANDS"
else
  echo "unexpected Docker invocation" >&2
  exit 2
fi
SH
chmod +x "$tmp/bin/docker"
export PATH="$tmp/bin:$PATH" HOMEPILOT_INSTALL_DIR="$install_dir" HOMEPILOT_TEST_COMMANDS="$tmp/commands"
"$repo/deploy/scripts/database-maintenance.sh" --status
grep -q 'PRAGMA page_count' "$tmp/commands"
"$repo/deploy/scripts/database-maintenance.sh" --checkpoint-passive
grep -q 'wal_checkpoint(PASSIVE)' "$tmp/commands"
if grep -q 'TRUNCATE\|VACUUM' "$tmp/commands"; then
  echo "Destructive or truncating maintenance was invoked" >&2
  exit 1
fi
if "$repo/deploy/scripts/database-maintenance.sh" --checkpoint-truncate >/dev/null 2>&1; then
  echo "Unsupported checkpoint mode was accepted" >&2
  exit 1
fi
echo "Database status and passive-only checkpoint command checks passed."
