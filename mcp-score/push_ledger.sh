#!/usr/bin/env bash
# Run in the mcp-data worktree. Both queued dates and mirror results supply new rows.
set -euo pipefail
log=archive/mirrors.jsonl
if [[ $# -eq 1 ]]; then
  [[ -s "$1" ]] || exit 0
  for attempt in 1 2 3 4; do
    # Rebuild from the latest branch each time, including after an ambiguous push failure.
    git fetch -q --depth=1 origin mcp-data
    git switch -q --detach FETCH_HEAD
    touch "$log"
    awk 'FILENAME == ARGV[1] {seen[$0]=1; next} !seen[$0]++' "$log" "$1" > "$1.missing"
    [[ -s "$1.missing" ]] || exit 0
    cat "$1.missing" >> "$log"
    git add "$log"
    git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -qm "Daily archive copies" -- "$log"
    git push -q origin HEAD:mcp-data && exit 0
  done
  exit 1
fi

# A signed manifest names the history commit by SHA. Merge mirror-only advances
# so that commit remains reachable, and stop on any other concurrent change.
for attempt in 1 2 3 4; do
  git push -q origin HEAD:mcp-data && exit 0
  git fetch -q origin mcp-data
  base=$(git merge-base HEAD FETCH_HEAD)
  [[ "$base" != "$(git rev-parse FETCH_HEAD)" ]] || exit 1
  [[ "$(git diff --name-only "$base" FETCH_HEAD)" == "$log" ]] || exit 1
  git merge -q --no-edit FETCH_HEAD
done
exit 1
