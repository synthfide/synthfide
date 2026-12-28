#!/bin/bash
# Publish every site Worker in two phases, so visitors never see some Workers on the new build and others on the old:
#   1. upload a new version of each Worker (not yet served); any failure stops here and the site stays as it was
#   2. once all uploads succeeded, make every new version live (seconds for all)
# Each call is tried 3 times. A Worker that does not exist yet is created by a plain deploy (no route points to it yet).
#   deploy.sh OUT   (OUT from split.py; WRANGLER is the absolute path)
set -uo pipefail
out=$1
try() { for i in 1 2 3; do "$@" && return 0; echo "attempt $i failed: $*"; sleep $((i * 10)); done; return 1; }
upload() {
  w=$(basename "$1"); cd "$1" || return 1
  if "$WRANGLER" versions list --json > /dev/null 2>&1; then
    try sh -c '"$WRANGLER" versions upload > upload.log 2>&1' || { cat upload.log; return 1; }
    v=$(grep -oE 'Worker Version ID: [0-9a-f-]+' upload.log | awk '{print $4}')
    [ -n "$v" ] || { cat upload.log; echo "$w: no version id"; return 1; }
    echo "$v" > version.txt; echo "uploaded $w $v"
  else
    try sh -c '"$WRANGLER" deploy > upload.log 2>&1' || { cat upload.log; return 1; }
    echo "created $w"
  fi
}
export -f upload try
ls -d "$out"/synthfide-site-* | xargs -P 8 -I{} bash -c 'upload "$@"' _ {} || { echo "an upload failed: nothing was made live"; exit 1; }
fail=0
for d in "$out"/synthfide-site-*; do
  [ -f "$d/version.txt" ] || continue
  (cd "$d" && try sh -c '"$WRANGLER" versions deploy "$(cat version.txt)@100%" --yes > live.log 2>&1') || { cat "$d/live.log"; fail=1; }
done
[ $fail -eq 0 ] && echo "all Workers live on the new build" || { echo "some Workers did not go live: the check step will show which files differ"; exit 1; }
