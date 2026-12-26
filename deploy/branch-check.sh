#!/usr/bin/env bash
# Files that live in the private repository never belong on a branch here, nor in its history.
# 只属于不公开仓库的文件，不能出现在这里任何分支或它的历史里。
#   branch-check.sh list          prints "<commit> branch <name>" and "<commit> pull <number>" for each that has them
#                                 列出含有这些文件的分支和 PR
#   branch-check.sh down <file>   takes down what that list names; leaves a branch that has changed since, and main and the data
#                                 branches; ends with 3 when something is left / 撤下名单里的分支和 PR；有剩下的就以 3 结束
# "list" reads refs/remotes/origin and refs/pull, which hold only open pull requests. / 只看未关闭的 PR。
set -euo pipefail
private=(mcp-server/rooms mcp-server/owner 'mcp-server/keys/*.ts' 'mcp-server/keys/*.py' 'mcp-server/keys/*.toml')
case "${1:-}" in
list)
  refs=$(git for-each-ref --format='%(objectname) %(refname)' refs/remotes/origin refs/pull)
  [ -n "$refs" ] || { echo "::error::No branches here / 没有取到分支" >&2; exit 1; }
  while read -r sha ref; do
    [ "$ref" != refs/remotes/origin/HEAD ] || continue
    # --full-history: also what a merge brought in and dropped again / 合并带进来又去掉的也算
    found=$(git rev-list -1 --full-history "$sha" -- "${private[@]}")
    [ -n "$found" ] || continue
    case $ref in
      refs/pull/*) n=${ref#refs/pull/}; echo "$sha pull ${n%%/*}" ;;
      *) echo "$sha branch ${ref#refs/remotes/origin/}" ;;
    esac
  done <<< "$refs" ;;
down)
  done=0 left=0
  while read -r sha kind name; do
    ok=1
    case "$kind $name" in
      "branch main"|"branch mcp-data"|"branch mcp-directories"|"branch mcp-tools") ok=0 ;;
      # only the very commit that was looked at / 只删检查过的那个提交
      branch\ *) git push -q --force-with-lease="refs/heads/$name:$sha" origin ":refs/heads/$name" > /dev/null 2>&1 || ok=0 ;;
      pull\ *) state=$(gh api -X PATCH "repos/$GITHUB_REPOSITORY/pulls/$name" -f state=closed --jq .state 2> /dev/null) && [ "$state" = closed ] || ok=0 ;;
    esac
    if [ $ok = 1 ]; then done=$((done + 1)); else left=$((left + 1)); fi
  done < "$2"
  echo "taken down / 已撤下: $done; left / 仍需处理: $left"
  [ $left = 0 ] || exit 3 ;;
*) echo "list or down <file>"; exit 2 ;;
esac
