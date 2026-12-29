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
container_dest="/data/restored-$stamp.db"
hp_compose run --rm --no-deps -T app python -c '
import contextlib, os, shutil, sqlite3, sys, tempfile
destination = sys.argv[1]
source_fd, source = tempfile.mkstemp(prefix="homepilot-restore-source-", suffix=".db", dir="/tmp")
restored_fd, restored = tempfile.mkstemp(prefix="homepilot-restore-verified-", suffix=".db", dir="/tmp")
os.close(restored_fd)
created = False
try:
    with os.fdopen(source_fd, "wb") as target:
        shutil.copyfileobj(sys.stdin.buffer, target, 1024 * 1024)
    with contextlib.closing(sqlite3.connect("file:" + source + "?mode=ro", uri=True, timeout=30)) as backup_db:
        with contextlib.closing(sqlite3.connect(restored, timeout=30)) as restored_db:
            backup_db.backup(restored_db)
            if restored_db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Restored SQLite integrity check failed")
    output_fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    created = True
    with os.fdopen(output_fd, "wb") as output, open(restored, "rb") as input_file:
        shutil.copyfileobj(input_file, output, 1024 * 1024)
        output.flush()
        os.fsync(output.fileno())
except BaseException:
    if created and os.path.exists(destination):
        os.unlink(destination)
    raise
finally:
    os.unlink(source)
    os.unlink(restored)
' "$container_dest" < "$backup"
echo "Restored as a separate file. The active database was not replaced: $dest"
