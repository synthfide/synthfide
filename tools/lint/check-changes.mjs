// Marks a pull request that changes the checks themselves: the rules, their lists of older places, what the
// formatter leaves out, the workflows, or a test. It says so in one comment on the pull request; it stops nothing.
// 合并请求改到检查本身时标出来：规则、旧清单、格式化的忽略名单、检查流程或测试。写成合并请求里的一条评论，只标出，不拦。
//
//   GITHUB_REPOSITORY=owner/repo GITHUB_TOKEN=… node tools/lint/check-changes.mjs [12]
//
// Without a number (or PR=12) it looks at every open one, and at those merged in the last hour.
// 不写编号时，检查所有开着的，以及最近一小时内合并的。
//
// It runs from main and only reads the change as text, so the change cannot switch it off.
// 它用 main 上的版本运行，只把改动当文字读，所以改动本身关不掉它。
import { pathToFileURL } from "node:url";

const WATCHED = [
  [/^\.github\//, "The workflow that runs the checks / 检查流程"],
  [/^(tools\/lint|mcp-server)\/(known-?[a-z]*|large-files)\.json$/, "The list of older places / 旧清单"],
  [/^tools\/lint\/(?!.*\.test\.mjs$)/, "The rules / 检查规则"],
  [
    /(^|\/)(\.prettierignore|\.prettierrc[^/]*|ruff\.toml|pyproject\.toml)$/,
    "Formatting and Python rules / 格式和 Python 规则",
  ],
  [
    /(^|\/)(tsconfig[^/]*\.json|vitest\.config\.[^/]+|scripts\/(?:test|check[-_\w]*)\.(?:mjs|py))$/,
    "How tests and types run / 测试和类型检查的设置",
  ],
];
const TEST = /(^|\/)tests?\/|\.test\.[a-z]+$|(^|\/)test_[^/]+\.py$/;
const CODE = /\.(m?[jt]sx?|cjs|py|ya?ml|sh)$/;
const CASE = /^\s*(?:(?:it|test)(?:\.\w+(?:\([^)]*\))?)*\s*\(|(?:async\s+)?def test_)/;
const VERSION =
  /^\s*"(?!(?:pre|post)?(?:test|build|lint|check|types?|format)\b)[^"]+"\s*:\s*"[~^]?\d+(?:\.\d+)+(?:[-+][\w.+-]+)?",?\s*$/;
const SOFTER = [
  [
    /\b(?:it|test|describe|suite)\.(?:skip|only|todo|skipIf|runIf|fails)\b|\bskip:\s*(?!false)|@?(?:unittest\.|pytest\.mark\.)(?:skip|xfail|expectedFailure)|\bskipTest\(/,
    "A test is skipped / 跳过测试",
  ],
  [
    /eslint-disable|#\s*noqa|#\s*type:\s*ignore|@ts-(?:ignore|expect-error|nocheck)|prettier-ignore|#\s*fmt:\s*(?:off|skip)|#\s*ruff:/,
    "A rule is switched off here / 这里关掉了规则",
  ],
  [/continue-on-error|\|\|\s*(?:true|:)(?:\s|$)/, "A failure is let through / 失败也放行"],
];

const lines = (patch, sign) =>
  (patch ?? "")
    .split("\n")
    .filter((l) => l[0] === sign)
    .map((l) => l.slice(1));

/** What a change does to the checks: [{file, what}], from GitHub's list of changed files. */
export function findings(files) {
  const [first, rest] = [[], []]; // the rules and lists come first / 规则和清单排在前面
  for (const { filename, previous_filename, status, patch, additions = 0, deletions = 0 } of files) {
    const names = [filename, previous_filename].filter(Boolean);
    const [added, gone] = [lines(patch, "+"), lines(patch, "-")];
    const watched = WATCHED.find(([re]) => names.some((n) => re.test(n)));
    const say = (what) => (watched ? first : rest).push({ file: filename, what });
    if (watched) say(`${watched[1]} (+${additions} −${deletions})`);
    const wasTest = TEST.test(previous_filename ?? filename);
    if (wasTest && (status === "removed" || !TEST.test(filename))) say("A test file is gone / 删掉了测试文件");
    else if (wasTest) {
      const fewer = gone.filter((l) => CASE.test(l)).length - added.filter((l) => CASE.test(l)).length;
      if (fewer > 0) say(`${fewer} fewer tests / 少了 ${fewer} 条测试`);
      // Any older line of a test may hold what it expects, so all of them count. / 测试里的旧内容都可能是要求，所以全算。
      if (deletions > 0)
        say(`Older lines of a test changed or removed ×${deletions} / 改了或删了测试里原有的 ${deletions} 行`);
    }
    if (/(^|\/)package\.json$/.test(filename) && [...added, ...gone].some((l) => l.trim() && !VERSION.test(l)))
      say("More than version numbers, such as the test command / 不只改了版本号，可能有测试命令");
    if (status !== "removed" && CODE.test(filename)) {
      for (const [re, what] of SOFTER) {
        const n = added.filter((l) => re.test(l)).length;
        if (n) say(n > 1 ? `${what} ×${n}` : what);
      }
    }
    // GitHub leaves the text out when a file changes a lot. / 改动太大时 GitHub 不给出内容。
    if (patch === undefined && additions + deletions > 0 && status !== "removed" && (CODE.test(filename) || watched))
      say("Too large to read here / 改动太大，这里读不到内容");
  }
  return [...first, ...rest];
}

export const MARK = "<!-- check-changes -->";
const plain = (s) => s.replace(/[`\r\n|<>]/g, "?");
const MOST = 40;

/** The comment for what was found. */
export function comment(found) {
  if (!found.length)
    return `${MARK}\nThe checks themselves are no longer changed here. / 这个合并请求现在没有改动检查本身。`;
  const rows = found.slice(0, MOST).map(({ file, what }) => `| \`${plain(file)}\` | ${what} |`);
  const more = found.length - rows.length;
  return [
    MARK,
    "**This pull request changes the checks themselves. / 这个合并请求改动了检查本身。**",
    "",
    "| File / 文件 | What / 改了什么 |",
    "| --- | --- |",
    ...rows,
    ...(more > 0 ? ["", `And ${more} more. / 另有 ${more} 处。`] : []),
  ].join("\n");
}

const NEWEST = "pulls?state=closed&sort=updated&direction=desc";
const HOUR = 3_600_000;
/** The numbers of the open pull requests and of those merged within the hour before `now`. */
export const recent = (open, closed, now) =>
  [...open, ...closed.filter((p) => p.merged_at && now - Date.parse(p.merged_at) < HOUR)].map((p) => p.number);

export async function main() {
  const { GITHUB_REPOSITORY: repo, GITHUB_TOKEN: token, GITHUB_API_URL: api = "https://api.github.com" } = process.env;
  const call = async (path, method = "GET", body) => {
    const r = await fetch(`${api}/repos/${repo}/${path}`, {
      method,
      headers: { authorization: `Bearer ${token}`, accept: "application/vnd.github+json" },
      body: body && JSON.stringify(body),
    });
    if (!r.ok) throw new Error(`GitHub answered ${r.status} for ${method} ${path}`);
    return r.json();
  };
  // Every page, or up to the one whose last entry is `enough`. / 逐页读取，读到 `enough` 认为够了为止。
  const all = async (path, enough = () => false) => {
    const out = [];
    for (let page = 1; ; page++) {
      const part = await call(`${path}${path.includes("?") ? "&" : "?"}per_page=100&page=${page}`);
      out.push(...part);
      if (part.length < 100 || enough(part.at(-1))) return out;
    }
  };
  const look = async (pr) => {
    const files = await all(`pulls/${pr}/files`);
    const found = findings(files);
    // GitHub lists at most 3000 files. / GitHub 最多列出 3000 个文件。
    if (files.length >= 3000)
      found.unshift({ file: "…", what: "Too many files to list them all / 文件太多，没有列全" });
    // Only a count: a file name is the author's own text, and the log reads some lines as commands.
    // 日志只写数量：文件名是别人写的文字，有些写法会被日志当成命令。
    console.log(`#${pr}: ${found.length} places / ${found.length} 处`);
    const old = (await all(`issues/${pr}/comments`)).find((c) => c.user?.type === "Bot" && c.body?.startsWith(MARK));
    const body = comment(found);
    if (old) {
      if (old.body !== body) await call(`issues/comments/${old.id}`, "PATCH", { body });
    } else if (found.length) await call(`issues/${pr}/comments`, "POST", { body });
  };
  const asked = process.argv[2] ?? process.env.PR;
  const now = Date.now();
  const older = (p) => now - Date.parse(p.updated_at) >= HOUR; // newest first: nothing after it was merged since
  const numbers = asked ? [asked] : recent(await all("pulls?state=open"), await all(NEWEST, older), now);
  for (const pr of numbers) {
    try {
      await look(pr);
    } catch (error) {
      console.error(`#${pr}: ${error.message}`); // the others still get their look / 其余的照常检查
      process.exitCode = 1;
    }
  }
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) await main();
