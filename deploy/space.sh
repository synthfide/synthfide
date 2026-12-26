#!/usr/bin/env bash
# The spaces and the ID site are kept in a repository of their own; deploy/space-version names the version that is live.
#   space.sh key           is the key that reads that repository still good? Says so a month before it ends
#   space.sh version       the version that is live: always one exact commit, never a name that can move
#   space.sh lay DIR       puts that repository's files (checked out in DIR) in their places here
#   space.sh quiet CMD...  runs a command and shows only test counts and Cloudflare's error numbers, because these logs are public
#   space.sh notes CMD...  the same, with the notices our own deploy.py and backup.py write; never for tests or other tools
# 空间和编号网站的代码在单独的仓库里，deploy/space-version 写明正式使用的版本。
set -euo pipefail
case "$1" in
  key)
    how="Make a new one and save it as SPACE_READ_TOKEN: deploy/space-key.md / 请换一把新的，步骤见 deploy/space-key.md"
    answer=$(curl -sS --retry 3 --max-time 30 -o /dev/null -D - -w 'status:%{http_code}\n' -H "authorization: Bearer ${SPACE_READ_TOKEN:-none}" https://api.github.com/repos/synthfide/synthfide-space | tr -d '\r')
    status=$(sed -n 's/^status://p' <<< "$answer")
    case "$status" in
      200) ;;
      401|403|404) echo "::error::The key that reads the space code no longer works ($status) / 读取空间代码的钥匙已失效. $how"; exit 1 ;;
      *) echo "::error::GitHub did not answer ($status); the key was not checked / GitHub 没有回应，钥匙没有核对"; exit 2 ;;
    esac
    ends=$(sed -n 's/^github-authentication-token-expiration: //Ip' <<< "$answer")
    [ -n "$ends" ] || { echo "The key has no last day / 这把钥匙没有到期日"; exit 0; }
    days=$(( ($(date -d "$ends" +%s) - $(date +%s)) / 86400 ))
    echo "The key works for $days more days / 钥匙还能用 $days 天"
    if [ "$days" -le 30 ]; then echo "::warning::The key that reads the space code ends in $days days / 读取空间代码的钥匙还有 $days 天到期. $how"; exit 3; fi ;;
  version)
    version=$(tr -d '[:space:]' < "$(dirname "$0")/space-version")
    [[ "$version" =~ ^[0-9a-f]{40}$ ]] || { echo "::error::deploy/space-version needs a full commit id / 需要完整的提交编号" >&2; exit 1; }
    echo "$version" ;;
  lay)
    from=$(cd "$2" && pwd); cd "$(dirname "$0")/.."
    [ -n "$(git -C "$from" ls-files mcp-server tests)" ] || { echo "::error::No files in $2 / 里面没有文件"; exit 1; }
    git -C "$from" ls-files -z mcp-server tests | while IFS= read -r -d '' f; do
      if [ -e "$f" ]; then echo "::error::$f is in both repositories / 两个仓库里都有这个文件"; exit 1; fi  # one file, one place
      mkdir -p "$(dirname "$f")"; cp "$from/$f" "$f"
    done ;;
  quiet|notes)
    notes=; [ "$1" = quiet ] || notes='^::(error|warning|notice)::.*|'
    shift; log=$(mktemp); code=0
    "$@" > "$log" 2>&1 || code=$?
    sed 's/\x1b\[[0-9;]*m//g' "$log" | grep -oE "$notes"'\[code: [0-9]+\]|^ *(Test Files|Tests) +([|(]?[0-9]+[)]?( (passed|failed|skipped|todo))?( \| | |$))+$|^Ran [0-9]+ tests|^# (tests|pass|fail) [0-9]+$' || true
    [ "$code" = 0 ] || echo "::error::This step failed; run it in a private copy to see why / 这一步没有成功，请在不公开的环境里重跑查看原因"
    rm -f "$log"; exit "$code" ;;
  *) echo "key, version, lay, quiet or notes / 可用：key、version、lay、quiet、notes"; exit 2 ;;
esac
