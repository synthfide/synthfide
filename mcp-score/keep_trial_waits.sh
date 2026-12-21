#!/usr/bin/env bash
set -euo pipefail
cd "$GITHUB_WORKSPACE/ledger"
git add -- trial-waits.json
git diff --cached --quiet || git commit -qm "Exercise waiting times"
bash ../mcp-score/push_ledger.sh
git fetch -q origin mcp-data
git show FETCH_HEAD:trial-waits.json | cmp - trial-waits.json
