#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
unit_dir="$repo_root/deploy/systemd"

if ! command -v systemd-analyze >/dev/null 2>&1; then
  echo "systemd-analyze is required to verify HomePilot timer calendars." >&2
  exit 127
fi

read_unit_value() {
  local file="$1"
  local key="$2"
  awk -F= -v key="$key" '$1 == key { print substr($0, index($0, "=") + 1); exit }' "$file"
}

timer_count=0
for timer in "$unit_dir"/homepilot-*.timer; do
  [[ -f "$timer" ]] || continue
  timer_count=$((timer_count + 1))
  service="${timer%.timer}.service"
  [[ -f "$service" ]] || { echo "Missing paired service for $(basename "$timer")." >&2; exit 1; }

  unit_name="$(read_unit_value "$timer" Unit)"
  calendar="$(read_unit_value "$timer" OnCalendar)"
  persistent="$(read_unit_value "$timer" Persistent)"
  delay="$(read_unit_value "$timer" RandomizedDelaySec)"
  [[ "$unit_name" == "$(basename "$service")" ]] || { echo "Timer target does not match its service file." >&2; exit 1; }
  [[ -n "$calendar" ]] || { echo "Timer calendar is missing." >&2; exit 1; }
  [[ "$calendar" == *" UTC" ]] || { echo "Timer calendar must explicitly use UTC." >&2; exit 1; }
  [[ "$persistent" == "true" ]] || { echo "Timer must catch up after downtime." >&2; exit 1; }
  [[ -n "$delay" ]] || { echo "Timer must define a randomized delay." >&2; exit 1; }
  systemd-analyze calendar "$calendar" >/dev/null

  exec_start="$(read_unit_value "$service" ExecStart)"
  [[ "$exec_start" == /opt/HomePilot/deploy/scripts/*.sh ]] || { echo "Service ExecStart is outside the HomePilot script directory." >&2; exit 1; }
  script_path="$repo_root/${exec_start#/opt/HomePilot/}"
  [[ -x "$script_path" ]] || { echo "Service script is missing or not executable: $(basename "$script_path")." >&2; exit 1; }
done

[[ "$timer_count" -eq 3 ]] || { echo "Expected 3 HomePilot timers, found $timer_count." >&2; exit 1; }
echo "HomePilot timer calendars and service contracts verified ($timer_count timers)."
