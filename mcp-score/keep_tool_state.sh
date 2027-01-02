#!/usr/bin/env bash
# Keep a state file as the single commit of its branch: the tool lists on mcp-tools, or the daily address checks on mcp-uptime.
# usage: keep_tool_state.sh STATE BASE [uptime]   (BASE: the commit the branch must still point to; empty: it must not exist)
# Prints the new commit. A push that gets no answer in two minutes counts as failed. The push replaces the branch only if it still points to BASE; a push that fails while the
# branch has not moved is tried again (up to 4 times), one that finds the branch moved stops at once.
set -euo pipefail
state=$1 base=$2
if [ "${3:-tools}" = uptime ]; then
  branch=mcp-uptime file=uptime.json.gz title="Address checks"
  python "$(dirname "$0")/uptime.py" valid "$state"  # only a valid state is ever kept
else
  branch=mcp-tools file=tools.json.gz title="Tool list state"
  python "$(dirname "$0")/tool_list.py" check "$state"
fi
blob=$(git hash-object -w "$state")
tree=$(printf '100644 blob %s\t%s\n' "$blob" "$file" | git mktree)
commit=$(git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit-tree "$tree" -m "$title $(date -u +%FT%TZ)")
for i in 1 2 3 4; do
  if timeout -k 10 120 git push -q --force-with-lease="refs/heads/$branch:$base" origin "$commit:refs/heads/$branch"; then
    echo "$commit"; exit 0
  fi
  set +e; now=$(timeout -k 10 60 git ls-remote --heads origin "$branch" | cut -f1); rc=$?; set -e
  if [ "$rc" -eq 0 ] && [ "$now" = "$commit" ]; then echo "$commit"; exit 0; fi  # the push arrived; only its answer was lost
  if [ "$rc" -eq 0 ] && [ "$now" != "$base" ]; then echo "$branch moved: not kept" >&2; exit 1; fi
  sleep $((i * 10))
done
echo "$branch could not be written" >&2; exit 1
