#!/usr/bin/env bash
# Run from mcp-score. Like mcp-tools, keep one commit and compare the old tip on every write.
set -euo pipefail
ref=refs/heads/mcp-directories
state="$RUNNER_TEMP/directory-state"
mkdir -p "$state" data/sources

keep_state() {
  local tree commit
  tree=$(for name in reserved snapshot.gz previous.gz; do
    if [[ -f "$state/$name" ]]; then
      blob=$(git hash-object -w "$state/$name")
      printf '100644 blob %s\t%s\n' "$blob" "$name"
    fi
  done | git mktree)
  commit=$(git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit-tree "$tree" -m "Directories $day")
  git push -q --force-with-lease="$ref:$base" origin "$commit:$ref"
  base=$commit
}

if [[ $1 == save ]]; then
  base=$(cat "$state/base")
  day=$(cat "$state/reserved")
  python directory_snapshot.py pack data/sources "$state/new.gz"
  python directory_snapshot.py unpack data/sources "$state/new.gz"
  if [[ -f "$state/snapshot.gz" ]]; then cp "$state/snapshot.gz" "$state/previous.gz"; fi
  mv "$state/new.gz" "$state/snapshot.gz"
  keep_state
  exit
fi

base=$(git ls-remote --heads origin "$ref" | cut -f1)
restored=false
invalid=false
if [[ -n $base ]]; then
  git fetch -q origin "$ref"
  base=$(git rev-parse FETCH_HEAD)
  git show "$base:reserved" > "$state/reserved"
  for name in snapshot.gz previous.gz; do
    if git cat-file -e "$base:$name" 2>/dev/null; then
      git show "$base:$name" > "$state/$name"
      if $restored; then break; fi  # retain the fallback across an interrupted collection
      if python directory_snapshot.py unpack data/sources "$state/$name"; then
        if [[ $name == previous.gz ]]; then cp "$state/$name" "$state/snapshot.gz"; fi
        restored=true
      else
        echo "::warning::Invalid $name"
        invalid=true
      fi
    fi
  done
fi
if ! $restored; then
  python directory_snapshot.py report data/sources "unavailable (legacy cache or previous Registry)"
  if $invalid && [[ $1 == reserve ]]; then exit 1; fi
fi
if [[ $1 == reserve ]]; then
  day=$(date -u +%F)
  if [[ -f "$state/reserved" ]]; then
    reserved=$(cat "$state/reserved")
    [[ $reserved =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || exit 1
    if [[ ! $reserved < $day ]]; then echo "Already reserved $day"; exit 0; fi
  fi
  # Reserve before the first request. A cancelled run also consumes this UTC slot.
  echo "$day" > "$state/reserved"
  keep_state
  echo "$base" > "$state/base"
  echo "day=$day" >> "$GITHUB_OUTPUT"
fi
