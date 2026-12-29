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
hp_compose run --rm --no-deps -T app sh -c '
set -eu
destination="$1"
source=/tmp/homepilot-restore-source.db
restored=/tmp/homepilot-restore-verified.db
complete=0
cleanup() {
  if [[ "$complete" != 1 ]]; then rm -f -- "$destination"; fi
  rm -f -- "$source" "$restored"
}
trap cleanup EXIT
cat > "$source"
chmod 0600 "$source"
python -c "import sqlite3; s=sqlite3.connect(\"file:$source?mode=ro\",uri=True,timeout=30); d=sqlite3.connect(\"$restored\",timeout=30); s.backup(d); assert d.execute(\"PRAGMA integrity_check\").fetchone()[0] == \"ok\"; d.close(); s.close()"
(set -C; cat "$restored" > "$destination")
complete=1
' restore "$container_dest" < "$backup"
echo "Restored as a separate file. The active database was not replaced: $dest"
