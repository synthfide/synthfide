#!/usr/bin/env bash
# Keep a tool-list state file as the single commit of the mcp-tools branch.
# usage: keep_tool_state.sh STATE BASE   (BASE: the commit the branch must still point to; empty: it must not exist)
# Prints the new commit. The push replaces the branch only if it still points to BASE; a push that fails while the
# branch has not moved is tried again (up to 4 times), one that finds the branch moved stops at once.
set -euo pipefail
state=$1 base=$2
python "$(dirname "$0")/tool_list.py" check "$state"  # only a valid state is ever kept
blob=$(git hash-object -w "$state")
tree=$(printf '100644 blob %s\ttools.json.gz\n' "$blob" | git mktree)
commit=$(git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit-tree "$tree" -m "Tool list state $(date -u +%FT%TZ)")
for i in 1 2 3 4; do
  if git push -q --force-with-lease="refs/heads/mcp-tools:$base" origin "$commit:refs/heads/mcp-tools"; then
    echo "$commit"; exit 0
  fi
  set +e; now=$(git ls-remote --heads origin mcp-tools | cut -f1); rc=$?; set -e
  if [ "$rc" -eq 0 ] && [ "$now" = "$commit" ]; then echo "$commit"; exit 0; fi  # the push arrived; only its answer was lost
  if [ "$rc" -eq 0 ] && [ "$now" != "$base" ]; then echo "mcp-tools moved: not kept" >&2; exit 1; fi
  sleep $((i * 10))
done
echo "mcp-tools could not be written" >&2; exit 1
