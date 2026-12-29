#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install
echo "HomePilot diagnostic summary (secret values are never printed)."
echo "Install path: configured"
echo "Compose project: $HP_PROJECT"
echo "Configured image: $( [[ "$(hp_image)" =~ @sha256:[a-fA-F0-9]{64}$ ]] && echo 'digest-pinned' || echo 'invalid-reference' )"
echo "Host port: $(sed -n 's/^HOMEPILOT_HOST_PORT=//p' "$HP_ENV_FILE" | tail -n 1)"
echo "Environment file permissions: $(stat -c '%a' "$HP_ENV_FILE")"
hp_compose ps --format 'table {{.Name}}\t{{.State}}\t{{.Health}}'
echo "Database file sizes (bytes):"
if hp_compose ps --services --filter status=running 2>/dev/null | grep -qx app; then
  hp_compose exec -T app python -c 'from pathlib import Path; base=Path("/data/homepilot.db"); print("database:", base.stat().st_size if base.exists() else "absent"); wal=Path(str(base)+"-wal"); print("WAL:", wal.stat().st_size if wal.exists() else "absent")' 2>/dev/null || echo "Database size query unavailable"
else echo "Database size query unavailable (application is not running)"; fi
echo "Sensitive environment values and raw container inspection are omitted."
