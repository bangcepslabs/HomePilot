#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install
dest="${1:-$HP_ROOT/backups/homepilot-$(date -u +%Y%m%dT%H%M%SZ).db}"
[[ "${2:-}" == "--yes" || $# -lt 2 ]] || { echo "Usage: backup.sh [destination.db] [--yes]" >&2; exit 2; }
[[ ! -e "$dest" ]] || { echo "Refusing to overwrite an existing backup" >&2; exit 1; }
install -d -m 0700 "$(dirname "$dest")"
tmp="$dest.tmp.$$"
trap 'rm -f -- "$tmp"' EXIT
code="$(cat <<'PY'
import os, sqlite3, sys, tempfile, shutil
source = sqlite3.connect("file:/data/homepilot.db?mode=ro", uri=True, timeout=30)
fd, path = tempfile.mkstemp(prefix="hp-backup-", suffix=".db")
os.close(fd)
try:
    target = sqlite3.connect(path)
    source.backup(target)
    if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok": raise SystemExit(3)
    target.close()
    with open(path, "rb") as stream: shutil.copyfileobj(stream, sys.stdout.buffer, 1024 * 1024)
finally:
    source.close()
    if os.path.exists(path): os.unlink(path)
PY
)"
hp_compose exec -T app python -c "$code" > "$tmp"
[[ -s "$tmp" ]] || { echo "SQLite online backup produced an empty file" >&2; exit 1; }
python3 - "$tmp" <<'PY'
import sqlite3, sys
db = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True)
assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
db.close()
PY
chmod 0600 "$tmp"
ln -- "$tmp" "$dest" || { echo "Refusing to replace an existing backup" >&2; exit 1; }
rm -- "$tmp"
trap - EXIT
echo "Consistent SQLite online backup created: $dest"
