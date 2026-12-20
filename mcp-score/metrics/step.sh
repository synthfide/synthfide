# BASH_ENV for workflow run steps. Children contribute to the same counter.
unset BASH_ENV
export SCORE_REQUESTS="$RUNNER_TEMP/requests-$GITHUB_ACTION-$$"
export PYTHONPATH="$GITHUB_WORKSPACE/mcp-score/metrics${PYTHONPATH:+:$PYTHONPATH}"
: > "$SCORE_REQUESTS"
curl() {
  echo 1 >> "$SCORE_REQUESTS.curl"
  command curl "$@"
}
: > "$SCORE_REQUESTS.curl"
score_start=$EPOCHREALTIME
score_finish() {
  local elapsed requests calls
  elapsed=$(awk -v start="$score_start" -v end="$EPOCHREALTIME" 'BEGIN {printf "%.2f", end-start}')
  requests=$(awk '{n+=$1} END {print n+0}' "$SCORE_REQUESTS")
  calls=$(wc -l < "$SCORE_REQUESTS.curl")
  echo "$GITHUB_JOB / $GITHUB_ACTION · ${elapsed}s · Python request headers / Python 发出的请求头 $requests · curl calls / curl 调用 $calls" | tee -a "$GITHUB_STEP_SUMMARY"
  echo "Counts omit other clients, untracked shells and interrupted Python runs. Each curl command counts once, including redirects. For timing only. / 未计入其他程序、未记录的子进程和异常退出的 Python 程序。curl 跳转也只计一次，仅供分析耗时。" >> "$GITHUB_STEP_SUMMARY"
}
trap score_finish EXIT
