#!/usr/bin/env bash
# Use only after the independent candidate N00 has finished.
set -euo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $# == 1 && $1 =~ ^[0-9][0-9]$ ]]
rev=$1
n="P02-E04-BATT-LAND-N00-r$rev"
[[ $(cat "evidence/$n.exit") == 0 ]]
venv-headless/bin/python analyze_e04_batt.py "$PWD" "evidence/$n-gate.json" "$rev" --nominal-gate
set -o noclobber
for c in F03 R00; do
  id="P02-E04-BATT-LAND-$c-r$rev"
  [[ ! -e "runs/$id" && ! -e "evidence/$id.exit" ]]
  if bash run_in_netns.sh e04-batt-land "$id" "$c"; then rc=0; else rc=$?; fi
  printf '%s\n' "$rc" > "evidence/$id.exit"
done
