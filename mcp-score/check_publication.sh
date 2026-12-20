#!/usr/bin/env bash
set -euo pipefail
paused="We could not confirm that the daily lists match. Publication is paused. / 暂时无法确认每日清单一致，已暂停发布。"
if ! gh api -H "Accept: application/vnd.github.raw+json" \
  "repos/$GITHUB_REPOSITORY/contents/archive/chain.jsonl?ref=mcp-data" > "$RUNNER_TEMP/current-chain" || [[ ! -s "$RUNNER_TEMP/current-chain" ]]; then
  echo "$paused"
  exit 1
fi
# a pull request republishes main's latest build; one made before the daily list was sealed into it is accepted
# only when its daily list is byte for byte the current one
if [[ "$GITHUB_EVENT_NAME" == pull_request && ! -e _site/mcp/archive/chain.sha256 ]]; then
  if [[ -s _site/mcp/archive/chain.jsonl ]] && cmp -s _site/mcp/archive/chain.jsonl "$RUNNER_TEMP/current-chain"; then
    echo "The daily list in this build matches the current one. / 这个版本的每日清单与当前一致。"
    exit 0
  fi
  echo "$paused"
  exit 1
fi
if ! python mcp-score/publication.py matches "$RUNNER_TEMP/current-chain"; then
  echo "$paused"
  if [[ "$GITHUB_EVENT_NAME" != pull_request && "$GITHUB_REF" == refs/heads/main ]]; then
    target=$(sha256sum "$RUNNER_TEMP/current-chain" | cut -d' ' -f1)
    gh api -X POST "repos/$GITHUB_REPOSITORY/actions/workflows/mcp-score.yml/dispatches" \
      -f ref=main -f 'inputs[quick]=true' -f 'inputs[deploy]=true' -f "inputs[target_chain]=$target"
  fi
  exit 1
fi
