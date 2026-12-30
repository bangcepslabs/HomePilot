#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
hp_require_install

candidate="${1:-$(hp_image)}"
[[ "$candidate" =~ ^[^[:space:]]+@sha256:[a-fA-F0-9]{64}$ ]] || {
  echo "Candidate must be an immutable image digest reference." >&2
  exit 2
}
current_file="$HP_STATE_DIR/current-image"
[[ -f "$current_file" && ! -L "$current_file" ]] || {
  echo "No regular recorded current-image file; candidate comparison is unavailable." >&2
  exit 1
}
current="$(cat -- "$current_file")"
[[ "$current" =~ ^[^[:space:]]+@sha256:[a-fA-F0-9]{64}$ ]] || {
  echo "Recorded current image is not a valid immutable reference." >&2
  exit 1
}

if [[ "$candidate" == "$current" ]]; then
  echo "Configured image matches the recorded current image; no update candidate is configured."
  exit 0
fi

if ! docker manifest inspect "$candidate" >/dev/null 2>&1; then
  echo "Candidate manifest could not be confirmed. Check registry access and digest; no local resources were changed." >&2
  exit 1
fi
echo "Candidate manifest is available and differs from the recorded image. This check did not pull or deploy it."
echo "Review schema compatibility and backup requirements before running update.sh."
