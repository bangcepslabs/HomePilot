#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install
hp_compose ps
port="$(sed -n 's/^HOMEPILOT_HOST_PORT=//p' "$HP_ENV_FILE" | tail -n 1)"
if curl --fail --silent --show-error --max-time 3 "http://127.0.0.1:${port}/ready" >/dev/null; then echo "ready endpoint returned success"; else echo "ready endpoint unavailable"; exit 1; fi
"$SCRIPT_DIR/automation-status.sh"
