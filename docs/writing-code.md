# Writing code here / 在这里写代码

New code follows one real module: [`mcp-server/src/agent-queue.ts`](../mcp-server/src/agent-queue.ts), with its tests in [`agent-queue.test.ts`](../mcp-server/test/agent-queue.test.ts). Read both before writing. Older files differ in places; follow this one.

新代码照一个正在用的模块写：`mcp-server/src/agent-queue.ts`，测试在 `agent-queue.test.ts`。动手前先读这两个文件。旧文件有些写法不同，以这个为准。

|                        | How / 做法                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | See / 看哪里                                          |
| ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| **Folders / 目录**     | One subject per file in `src/`, one test file per subject in `test/`, no deeper folders. Something retired moves to a file of its own.<br>`src/` 里一个文件只管一件事，`test/` 里一件事一个测试文件，不再分层。停用的东西单独放一个文件。                                                                                                                                                                                                                                              | `src/agent-queue.ts`, `src/retired-notes.ts`          |
| **Names / 命名**       | Files are named after the thing, in lower case with hyphens; the test and the Python side use the same name. Functions say what they do; limits are named constants.<br>文件用小写加连字符，写清管什么，测试和 Python 那边同名。函数名说明做什么，上限写成有名字的常量。                                                                                                                                                                                                               | `agents/agent_queue.py`, `submitAgent`, `NET_PER_DAY` |
| **Errors / 错误**      | What the caller can expect to go wrong is a returned value with a message in English and Chinese. An unexpected error is caught once, at the outside, logged as a fixed text and answered as `unavailable`. The log never carries the error, an address or a network. "Not known" is never answered as "no".<br>预料得到的情况作为返回值，带中英文说明。意外错误只在最外层接一次，记一句固定的话，回答 `unavailable`。日志不写错误原文、地址和网络。没查到就说没查到，不能当成“没有”。 | `SubmitResult`, `M`, the `catch` in `submitAgent`     |
| **Imports / 导入**     | A module gets the database, secrets and lookups as arguments; only the entry files (`worker.ts` for the live endpoint, `index.ts` and `server.ts` for the npm package) read the environment, and no module imports them. For types, `import type`. Reuse a rule that exists instead of writing it again.<br>数据库、密钥和查询由参数传进来，只有入口文件读环境变量（线上是 `worker.ts`，npm 包是 `index.ts` 和 `server.ts`），模块不反过来引用入口。只要类型时用 `import type`。已有的规则直接用，不再写一份。                                                                                                               | `SubmitDeps`, `unsafeReason`, `keyed` |
| **Tests / 测试**       | Each test is named after the rule it pins. What touches the database runs the real SQL in SQLite; what depends on the time gets a fixed one. Test the limit, two requests at once, and the failing case. A fix starts with a test that fails on the old code.<br>一条测试管一条规矩，名字就是那条规矩。涉及数据库的用 SQLite 跑真实的 SQL，和时间有关的把时间写死。要测上限、同时到达的两个请求和出错的情况。修问题先写在旧代码上失败的测试。                                                                                                                  | `agent-queue.test.ts`, `test/sqlite.ts`               |
| **Not allowed / 禁止** | An error dropped in silence. Checking a limit in one statement and writing in another. Keeping an address or a network that is not needed. Casting outside data to a type instead of checking it. Making a `VerifiedOwner` without a check. A copy of code that exists.<br>悄悄吞掉错误；先查上限、再另写一句写入；保存用不着的地址或网络；外面来的数据不检查就强转类型；不经核实生成 `VerifiedOwner`；复制已有的代码。                                                                | `INSERT INTO agent_queue … SELECT … WHERE` in `submitAgent`, `src/verified-owner.ts`   |

## Before you hand it over / 交出之前

```bash
npm ci --prefix mcp-server && npm ci --prefix tools/lint && pip install ruff==0.17.8 mypy==2.5.0
cd mcp-server && npm run build && npm test && cd ..
npx prettier@3.10.3 --write . && ruff format . && ruff check .
node tools/lint/check.mjs     # what fails says how to put it right / 不通过时会写明怎么改
node tools/lint/types.mjs     # look at what is new / 看新增的提示
```

A mistake made twice becomes a rule in `tools/lint/` or a test. / 同一种错出现两次，就加一条 `tools/lint/` 规则或一条测试。
