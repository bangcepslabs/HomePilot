#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install
mode="${1:---status}"
[[ "$mode" == "--status" || "$mode" == "--checkpoint-passive" ]] || {
  echo "Usage: database-maintenance.sh [--status|--checkpoint-passive]" >&2
  exit 2
}

if ! hp_compose ps --services --filter status=running 2>/dev/null | grep -qx app; then
  echo "HomePilot app container is not running; no database operation was attempted." >&2
  exit 1
fi

if [[ "$mode" == "--status" ]]; then
  code='import json, sqlite3
from pathlib import Path
p=Path("/data/homepilot.db")
db=sqlite3.connect("file:/data/homepilot.db?mode=ro", uri=True, timeout=5)
result={"database_bytes": p.stat().st_size if p.exists() else None,
        "wal_bytes": Path(str(p)+"-wal").stat().st_size if Path(str(p)+"-wal").exists() else 0,
        "journal_mode": db.execute("PRAGMA journal_mode").fetchone()[0],
        "page_size": db.execute("PRAGMA page_size").fetchone()[0],
        "page_count": db.execute("PRAGMA page_count").fetchone()[0],
        "freelist_pages": db.execute("PRAGMA freelist_count").fetchone()[0],
        "wal_autocheckpoint_pages": db.execute("PRAGMA wal_autocheckpoint").fetchone()[0]}
print(json.dumps(result, sort_keys=True))
db.close()'
else
  code='import json, sqlite3
db=sqlite3.connect("/data/homepilot.db", timeout=5)
db.execute("PRAGMA busy_timeout=5000")
busy, log_frames, checkpointed_frames = db.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
print(json.dumps({"mode":"PASSIVE","busy":busy,
                  "wal_frames":log_frames,
                  "checkpointed_frames":checkpointed_frames}, sort_keys=True))
db.close()'
fi
hp_compose exec -T app python -c "$code"
