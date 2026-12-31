#!/usr/bin/env bash
# Namespace setup is privileged; all experiment processes are non-root.
set -euo pipefail
umask 077
base=$(realpath -- "$(dirname -- "${BASH_SOURCE[0]}")")
[[ $# -ge 2 && "$1" =~ ^(e01|e02|e03|e04|e04-batt-land|e05-ground|e05-flight)$ && "$2" =~ ^[a-zA-Z0-9][-_.a-zA-Z0-9]*$ ]]
extra=()
if [[ $1 == e03 ]]; then
  [[ $# -eq 3 && $3 =~ ^(0|2|4)$ ]]
  test -s "$base/evidence/e03-plan.md"
  extra=(--wind-mps "$3" --reference-params "$base/runs/P02-E02-r03/mav.parm" --fdm-layout "$base/evidence/e03-fdm-layout.json")
elif [[ $1 == e04 ]]; then
  [[ $# -eq 3 && $3 =~ ^(N00|F01|R01|F02|R02|F03|R03)$ ]]
  test -s "$base/evidence/e04-plan.md"
  extra=(--case "$3" --reference-params "$base/runs/P02-E02-r03/mav.parm")
elif [[ $1 == e04-batt-land ]]; then
  [[ $# -eq 3 && $3 =~ ^(N00|F03|R00)$ && $2 =~ ^P02-E04-BATT-LAND-${3}-r[0-9][0-9]$ ]]
  test -s "$base/evidence/e04-batt-land-plan.md"
  extra=(--case "$3" --reference-params "$base/runs/P02-E02-r03/mav.parm")
elif [[ $1 == e05-ground || $1 == e05-flight ]]; then
  phase=${1#e05-}; phase=${phase^^}
  [[ $# -eq 3 && $3 =~ ^(H00|H25|H50)$ && $2 =~ ^P02-E05-${3}-${phase}-r[0-9][0-9]$ ]]
  test -s "$base/evidence/e05-plan.md"
  if [[ $1 == e05-flight ]]; then test -s "$base/evidence/e05-ground-gate.json"; fi
  extra=(--case "$3" --reference-params "$base/runs/P02-E02-r03/mav.parm")
else
  [[ $# -eq 2 ]]
fi
user=$(id -un)
[[ $user != root ]]
mkdir -p "$base/runs" "$base/evidence"
test -x "$base/ardupilot/build/sitl/bin/arducopter"
test -x "$base/venv-headless/bin/mavproxy.py"
out="$base/runs/$2"
test ! -e "$out" && test ! -e "$base/evidence/$2.log"
/usr/bin/time -v sudo -n unshare --net --fork --kill-child /bin/bash -c '
  set -euo pipefail
  ip link set dev lo up
  user=$1; home=$2; base=$3; mode=$4; out=$5; shift 5
  exec runuser -u "$user" -- /usr/bin/env -i HOME="$home" LANG=C.UTF-8 PATH="$base/venv-headless/bin:/usr/bin:/bin" \
    "$base/venv-headless/bin/python" -u "$base/run_quad_smoke.py" "$mode" "$base/ardupilot" "$out" "$@"
' launcher "$user" "$HOME" "$base" "$1" "$out" "${extra[@]}" 2>&1 | tee "$base/evidence/$2.log"
