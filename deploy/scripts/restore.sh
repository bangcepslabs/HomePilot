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
hp_compose run --rm --no-deps -T app sh -c 'cat > /tmp/homepilot-restore-source.db && chmod 0600 /tmp/homepilot-restore-source.db && python -c '\''import os, shutil, sqlite3, tempfile; destination="/data/restored-'"$stamp"'.db"; fd, temporary=tempfile.mkstemp(prefix="homepilot-restore-",suffix=".db",dir="/tmp"); os.close(fd); s=None; d=None; created=False; complete=False
try:
 s=sqlite3.connect("file:/tmp/homepilot-restore-source.db?mode=ro",uri=True,timeout=30); d=sqlite3.connect(temporary,timeout=30); s.backup(d); assert d.execute("PRAGMA integrity_check").fetchone()[0] == "ok"; d.close(); d=None; s.close(); s=None
 with open(temporary,"rb") as source:
  out=os.open(destination,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
  created=True
  with os.fdopen(out,"wb") as target: shutil.copyfileobj(source,target,1024*1024); target.flush(); os.fsync(target.fileno())
 complete=True
finally:
 if d is not None: d.close()
 if s is not None: s.close()
 if created and not complete and os.path.exists(destination): os.unlink(destination)
 if os.path.exists(temporary): os.unlink(temporary)\''' < "$backup"
echo "Restored as a separate file. The active database was not replaced: $dest"
