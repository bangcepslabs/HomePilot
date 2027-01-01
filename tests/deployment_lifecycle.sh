#!/usr/bin/env bash
set -Eeuo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
install_dir="$RUNNER_TEMP/homepilot-phase8-install"
volume="homepilot-phase8-ci"
if [[ -n "$GITHUB_RUN_ID" ]]; then volume="$volume-$GITHUB_RUN_ID"; fi
port=18194
registry=localhost:5001/homepilot
evidence="$repo/artifacts/verification/phase8/deployment-lifecycle.md"
mkdir -p "$(dirname "$evidence")"
printf '# Phase 8 isolated deployment lifecycle\n\nResult: running\n' > "$evidence"
failed_line=unknown
trap 'failed_line=$LINENO' ERR
cleanup() {
  if [[ -f "$install_dir/.env.production" ]]; then
    docker compose --project-name homepilot --env-file "$install_dir/.env.production" -f "$install_dir/deploy/compose.yaml" down --remove-orphans >/dev/null 2>&1 || true
  fi
  docker volume rm "$volume" >/dev/null 2>&1 || true
  docker rm -f homepilot-phase8-registry >/dev/null 2>&1 || true
}
finish() {
  status=$?
  trap - EXIT
  trap - ERR
  if (( status != 0 )); then
    {
      printf '# Phase 8 isolated deployment lifecycle\n\nResult: failed at script line %s (exit %s).\n' "$failed_line" "$status"
      if [[ -f "$install_dir/automation-status/restore-verification.json" ]]; then
        printf '\n## Restore verification status (safe projection)\n\n'
        python3 - "$install_dir/automation-status/restore-verification.json" <<'PY'
import json, pathlib, sys
try:
    value = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    status = value.get("status")
    code = value.get("error_code")
    size = value.get("backup_size_bytes")
    allowed = {
        "RESTORE_CHECK_FAILED", "NO_VERIFIED_BACKUP", "INSUFFICIENT_SCRATCH_SPACE",
        "IMAGE_NOT_DIGEST_PINNED", "BACKUP_COPY_MISMATCH", "INPUT_INTEGRITY_FAILED",
        "INPUT_NOT_READABLE", "INPUT_SQLITE_ERROR", "INPUT_SQLITE_CANTOPEN",
        "INPUT_SQLITE_NOTADB", "INPUT_SQLITE_CORRUPT", "INPUT_SQLITE_READONLY",
        "INPUT_SQLITE_IOERR", "INPUT_SQLITE_BUSY", "INPUT_SQLITE_OTHER",
        "INPUT_INTEGRITY_MISMATCH",
        "BACKUP_COPY_IN_CONTAINER_FAILED", "MIGRATION_FAILED",
        "POST_MIGRATION_INTEGRITY_FAILED", "CONTAINER_START_FAILED",
    }
    if status not in {"RUNNING", "SUCCEEDED", "FAILED"} or (code is not None and code not in allowed):
        raise ValueError
    print(f"status={status} error_code={code or '-'} backup_size_bytes={size or '-'}")
except (OSError, ValueError, json.JSONDecodeError):
    print("status projection unavailable or invalid")
PY
      fi
      if [[ -f "$install_dir/.env.production" ]]; then
        printf '\n## Container state\n\n'
        docker compose --project-name homepilot --env-file "$install_dir/.env.production" -f "$install_dir/deploy/compose.yaml" ps --all || true
        printf '\n## Recent application log\n\n'
        docker compose --project-name homepilot --env-file "$install_dir/.env.production" -f "$install_dir/deploy/compose.yaml" logs --no-color --tail=80 app || true
      fi
    } > "$evidence"
  fi
  cleanup
  exit "$status"
}
trap finish EXIT

docker run -d --name homepilot-phase8-registry -p 127.0.0.1:5001:5000 registry:2 >/dev/null
docker build --target runtime -t "$registry:ci" "$repo"
docker push "$registry:ci" >/dev/null
docker pull "$registry:ci" >/dev/null
image="$(docker image inspect --format '{{index .RepoDigests 0}}' "$registry:ci")"
[[ "$image" =~ @sha256:[a-f0-9]{64}$ ]]

mkdir -p "$install_dir"
cp "$repo/deploy/.env.production.example" "$install_dir/.env.production"
sed -i "s#^HOMEPILOT_IMAGE=.*#HOMEPILOT_IMAGE=$image#; s#^HOMEPILOT_HOST_PORT=.*#HOMEPILOT_HOST_PORT=$port#; s#^HOMEPILOT_VOLUME_NAME=.*#HOMEPILOT_VOLUME_NAME=$volume#" "$install_dir/.env.production"
chmod 0600 "$install_dir/.env.production"
HOMEPILOT_INSTALL_DIR="$install_dir" "$repo/deploy/scripts/deploy.sh"
for _ in $(seq 1 60); do curl --fail --silent "http://127.0.0.1:$port/ready" >/dev/null && break; sleep 2; done
curl --fail --silent "http://127.0.0.1:$port/ready" >/dev/null

backup="$RUNNER_TEMP/homepilot-phase8-backup.db"
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/backup.sh" "$backup" --yes
python3 - "$backup" <<'PY'
import sqlite3, sys
with sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True) as db:
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
PY
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/restore.sh" "$backup" --yes
restored="$(docker compose --project-name homepilot --env-file "$install_dir/.env.production" -f "$install_dir/deploy/compose.yaml" exec -T app python -c 'import os; print(sum(n.startswith("restored-") for n in os.listdir("/data")))' | tr -d '\r')"
test "$restored" = 1
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/backup.sh"
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/restore-verify.sh"
python3 - "$install_dir/automation-status/restore-verification.json" <<'PY'
import json, pathlib, sys
status = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
assert status["schema_version"] == 1
assert status["status"] == "SUCCEEDED"
assert status["backup_size_bytes"] > 0
assert status["error_code"] is None
assert set(status) == {
    "schema_version", "status", "started_at_utc", "finished_at_utc",
    "backup_size_bytes", "error_code",
}
PY

cat > "$RUNNER_TEMP/Dockerfile.updated" <<EOF
FROM $image
LABEL org.homepilot.ci.update="phase8"
EOF
docker build -f "$RUNNER_TEMP/Dockerfile.updated" -t "$registry:update" "$repo"
docker push "$registry:update" >/dev/null
docker pull "$registry:update" >/dev/null
updated_image="$(docker image inspect --format '{{index .RepoDigests 0}}' "$registry:update")"
sed -i "s#^HOMEPILOT_IMAGE=.*#HOMEPILOT_IMAGE=$updated_image#" "$install_dir/.env.production"
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/update.sh"
curl --retry 30 --retry-delay 2 --retry-connrefused --fail --silent "http://127.0.0.1:$port/ready" >/dev/null
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/rollback.sh" --yes
curl --retry 30 --retry-delay 2 --retry-connrefused --fail --silent "http://127.0.0.1:$port/ready" >/dev/null
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/status.sh"
HOMEPILOT_INSTALL_DIR="$install_dir" "$install_dir/deploy/scripts/diagnose.sh"
if docker volume ls --quiet --filter label=com.homepilot.temporary=migration-check | grep -q .; then
  echo "Update left a temporary migration-check volume behind." >&2
  exit 1
fi

cat > "$evidence" <<EOF
# Phase 8 isolated deployment lifecycle

- Linux runner: $(uname -a)
- Deployment: passed using isolated project homepilot, test port $port, and dedicated volume $volume.
- Update: passed after migration check on a disposable SQLite copy.
- Update migration check: copied the backup into a private, uniquely named HomePilot scratch volume; the workflow verified that the scratch volume was removed after update.
- Online backup: passed and SQLite integrity check passed.
- Restore: passed to a separate database file; active DB was retained.
- Isolated restore verification: passed SQLite integrity check, Alembic head migration, and post-migration integrity check in a network-disabled, read-only container with a disposable scratch database.
- Image rollback: passed with DB retained.
- Readiness before/after update and rollback: passed.
- Cleanup: workflow removes only the project resources and volume named above; registry container is test-only.
- No production services or credentials were connected.
EOF
