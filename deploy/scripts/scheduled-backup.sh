#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install
"$SCRIPT_DIR/backup.sh"
"$SCRIPT_DIR/backup-retention.sh" --apply
