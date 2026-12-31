#!/usr/bin/env bash
# Continue only after N00 succeeds. Always preserve failed cases and try the paired clean recovery.
set -euo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $# -eq 1 && $1 =~ ^[0-9]{2}$ ]]
rev=$1
test -s evidence/e04-plan.md && test -s evidence/e04-rc-layout.json
n="P02-E04-N00-r$rev"
grep -q '^observed ' "evidence/$n.log"
test -s "runs/$n/process-summary.json"
set -o noclobber
for c in F01 R01 F02 R02 F03 R03; do
  id="P02-E04-$c-r$rev"
  [[ ! -e "runs/$id" && ! -e "evidence/$id.log" && ! -e "evidence/$id.exit" ]]
  if bash run_in_netns.sh e04 "$id" "$c"; then rc=0; else rc=$?; fi
  printf '%s\n' "$rc" > "evidence/$id.exit"
  printf '%s %s %s\n' "$(date --iso-8601=seconds)" "$id" "$rc"
done
