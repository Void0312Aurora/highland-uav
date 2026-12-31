#!/usr/bin/env bash
# Namespace setup is privileged; all experiment processes are non-root.
set -euo pipefail
umask 077
base=$(realpath -- "$(dirname -- "${BASH_SOURCE[0]}")")
[[ $# -eq 2 && "$1" =~ ^(e01|e02)$ && "$2" =~ ^[a-zA-Z0-9][-_.a-zA-Z0-9]*$ ]]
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
  exec runuser -u "$1" -- /usr/bin/env -i HOME="$2" LANG=C.UTF-8 PATH="$3/venv-headless/bin:/usr/bin:/bin" \
    "$3/venv-headless/bin/python" -u "$3/run_quad_smoke.py" "$4" "$3/ardupilot" "$5"
' launcher "$user" "$HOME" "$base" "$1" "$out" 2>&1 | tee "$base/evidence/$2.log"
