# Rules the code relies on / 代码依赖的规矩

Each rule is proved by the test named next to it (exhaustive, randomized or targeted). Found counterexamples are fixed and listed in [regressions.json](regressions.json).
每条规矩都由右侧测试证明（穷举、随机或定向）。找到的反例已修复，并记入 [regressions.json](regressions.json)。

| # | Rule / 规矩 | Proof / 证明 |
|---|---|---|
| 1 | Python and TypeScript give every URL the same id (or both refuse it) / 两端对任何 URL 给出相同 id | 3,000 random URLs: `Ids.test_random_vectors_file_is_current` + `ts: matches the site build on 3,000 random URLs`; 52 hand cases in `id_vectors.json` |
| 2 | Canonical paths are idempotent / 规范化路径幂等 | `Ids.test_canonical_path_is_idempotent` |
| 3 | Two URLs share an id only when they name the same card, or are the host's root and well-known aliases / 只有同一张卡片或主机别名才共用 id | `Ids.test_ids_are_safe_and_name_one_card` (the 10-hex suffix makes a chosen collision with a given card take about 2^40 tries, and `check_agent` compares the card URL again) |
| 4 | Every id stays inside the output folders / id 不会越出输出目录 | `Ids.test_ids_are_safe_and_name_one_card`, `Regressions.test_build_never_writes_outside_its_folders` |
| 5 | One profile per id, whatever the input order / 无论输入顺序，每个 id 只有一份档案 | `Ids.test_one_profile_per_id_whatever_the_order` |
| 6 | Score is null or an integer 0–100, published at ≥80% coverage, 100 only when every applicable check passed, by the MCP score's exact formula / 分数规则与 MCP 完全一致 | `Scores.test_every_status_combination` (all 708,588 combinations) |
| 7 | An unknown check never scores lower than the same check failed / 未知永远不比失败更差 | `Scores.test_unknown_is_never_worse_than_failed` |
| 8 | History chain verifies after any sequence of days; no change event involves an unknown value; a day is never written twice / 历史链在任意序列后可验证，未知值不产生变化事件，同一天不重复写入 | `History.test_random_histories_stay_consistent` (25 random 12-day histories) |
| 9 | Changing any past day breaks the chain / 改动过去任何一天都会断链 | `History.test_any_edit_to_a_past_day_breaks_the_chain` |
| 10 | Stale or future data is always `unknown`; `mismatch` needs a real payee comparison; `no_known_issue` for sharing data or paying needs every fact on file / 过期即 unknown；mismatch 必须真实比对；提供数据或付款时 no_known_issue 要求证据齐全 | `ts: holds for 20,000 random profiles and inputs` |
| 11 | Removal needs two 404s in a row / 连续两次 404 才算撤下 | `Build.test_removal_needs_two_404s_in_a_row` |
| 12 | The agents job can fail without stopping the MCP score / agents 作业失败不影响 MCP 分数 | `Regressions.test_daily_job_keeps_the_mcp_score_independent` |

Limits stated, not hidden / 如实写明的边界: the hash chain shows a changed day; it cannot show a history recomputed from the first day, which the public git log of the `mcp-data` branch records. 哈希链能发现某一天被改动，不能单独证明整条历史未被从头重算；后者由 `mcp-data` 分支的公开 git 记录体现。
