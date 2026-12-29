#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install
[[ $# -ge 1 ]] || { echo "Usage: restore.sh BACKUP.db [--yes]" >&2; exit 2; }
backup="$(realpath -- "$1")"
[[ -f "$backup" ]] || { echo "Backup file not found" >&2; exit 1; }
python3 - "$backup" <<'PY'
import sqlite3, sys
with sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True) as db:
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok": raise SystemExit("Backup integrity check failed")
PY
stamp="$(date -u +%Y%m%dT%H%M%S)-$(date +%s%N)"
dest="$HP_ROOT/data/restored-$stamp.db"
[[ ! -e "$dest" ]] || { echo "Refusing to overwrite restore destination" >&2; exit 1; }
hp_confirm "${2:-}" "Restore as separate database $dest? Active database will not change." || exit 1
hp_compose run --rm --no-deps -v "$backup:/restore.db:ro" app python -c 'import os, sqlite3; p="/data/restored-'"$stamp"'.db"; fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600); os.close(fd); s=sqlite3.connect("file:/restore.db?mode=ro",uri=True); d=sqlite3.connect(p); s.backup(d); assert d.execute("PRAGMA integrity_check").fetchone()[0] == "ok"; d.close(); s.close()'
echo "Restored as a separate file. The active database was not replaced: $dest"
