import { describe, expect, it } from "vitest";
import { PLAIN, complete, verdict } from "../src/verdict.js";
import { LABELS, NotFound, type Check, type Report, type ScoreClient } from "../src/data.js";
import { echoOf, parseTarget } from "../src/lookup.js";
import { checkResult, locateTarget } from "../src/tools.js";

const ALL = Object.keys(LABELS);
const report = (score: number | null, miss: string[] = [], more: Partial<Report> = {}): Report => ({
  name: "x/y",
  score,
  status: Object.fromEntries(ALL.map((id) => [id, miss.includes(id) ? "miss" : "pass"])),
  ...more,
});
const scored = (score: number | null, miss: string[] = [], more: Partial<Report> = {}, reg = "active"): Check => ({
  status: score == null ? "insufficient_evidence" : "scored",
  query: "x/y",
  report: report(score, miss, more),
  candidates: [],
  facts: { name: "x/y", title: "", score, scored: true, kind: "", registry_status: reg, stars: null, description: "" },
});
const both = (k: Check) => [verdict(k, "en"), verdict(k, "zh")];

describe("verdict: one plain sentence", () => {
  it.each(["parameters", "npm", "pypi", "oci", "package", "registry", "remotes", "repository", "owner"])(
    "dates a change to %s without overriding a stop or a pending result",
    (field) => {
      const date = "2026-12-09";
      const changes = [{ field, date, from: ["old"], to: field === "parameters" ? [] : ["new"] }];
      for (const [k, level] of [
        [scored(100, [], { changes }), "look"],
        [scored(null, [], { changes }), "wait"],
        [scored(95, [], { changes }, "deleted"), "stop"],
      ] as const) {
        const [en, zh] = both(k);
        expect(zh.text).toContain("最近有变化，建议重新确认");
        expect(en.text).toContain("check again");
        for (const v of [en, zh]) {
          expect(v.level).toBe(level);
          expect(v.text).toContain(date);
          expect(v.text).not.toMatch(/放心装|Good to install/);
        }
      }
    },
  );

  it("does not treat an unrelated change, a missing owner or an extra install option as a replacement", () => {
    const changes = [
      { field: "tools", from: false, to: true },
      { field: "owner", from: null, to: "abc" },
      { field: "remotes", from: ["a"], to: ["a", "b"] },
      { field: "npm", from: ["one"], to: null },
    ].map((e) => ({ ...e, date: "2026-12-09" }));
    expect(both(scored(100, [], { changes }))).toEqual(both(scored(100)));
  });

  it("keeps the disclosure gap alongside a dated change reminder", () => {
    const date = "2026-12-09";
    const changes = [{ field: "owner", date, from: "a", to: "b" }];
    const [en, zh] = both(scored(94, ["security"], { changes }));
    expect(en.text).toContain("Public information is missing a security contact.");
    expect(zh.text).toContain("公开信息缺少安全问题联系方式。");
    for (const v of [en, zh]) {
      expect(v.level).toBe("look");
      expect(v.text).toContain(date);
    }
  });

  it("reports the gap even at a high score", () => {
    expect(verdict(scored(94, ["security"]), "zh")).toEqual({
      level: "go",
      text: "公开信息缺少安全问题联系方式，实际调用还没有公开练习结果。",
    });
    expect(verdict(scored(94, ["security"]), "en")).toEqual({
      level: "go",
      text: "Public information is missing a security contact, and there are no public exercise results for actual tool calls yet.",
    });
  });

  it("every check has everyday words, in both languages, with no check id left over", () => {
    expect(PLAIN.map((p) => p[0]).sort()).toEqual(
      ALL.filter((id) => !["active", "distribution", "version_match"].includes(id)).sort(),
    ); // those three have a sentence of their own
    for (const [, en, zh] of PLAIN) {
      expect(en).toMatch(/^[a-z]/);
      expect(zh).toMatch(/[\u4e00-\u9fff]/);
    }
  });

  it("explains each missing check in concerns and summary", () => {
    const client = { page: () => "", cardUrl: () => "" } as unknown as ScoreClient;
    for (const id of ALL)
      for (const lang of ["en", "zh"] as const) {
        const out = checkResult(client, scored(90, [id]), lang).structuredContent;
        expect(out.concerns).toHaveLength(1);
        const gap = out.concerns[0];
        expect(gap).not.toBe(id);
        expect(gap).not.toBe(LABELS[id][lang === "zh" ? 1 : 0]);
        expect(out.summary).toContain(gap);
        expect(out.summary).not.toMatch(/Missing:|缺少：/);
        if (id === "versions")
          expect(gap).toBe(lang === "zh" ? "没找到公开的版本记录" : "No public version history found");
      }
  });

  it("names the two most important gaps, and says there are more", () => {
    const [en, zh] = both(scored(70, ["versions", "license", "security", "docs"]));
    expect(zh).toEqual({ level: "ok", text: "公开信息缺少安全问题联系方式和许可证等。" });
    expect(en.text).toBe("Public information is missing a security contact and a license, among others.");
  });

  it("describes disclosure without giving permission to install", () => {
    expect(verdict(scored(100), "en").text).toBe(
      "Its public information is complete, and there are no public exercise results for actual tool calls yet.",
    );
    for (const k of [scored(100), scored(98, ["docs"]), scored(95, [], { pending: 1 }), scored(70)]) {
      for (const v of both(k)) expect(v.text).not.toMatch(/to install|放心装|可以装/i);
    }
  });

  it("goes by score: 90 and up, 60 and up, below 60", () => {
    expect(verdict(scored(100), "zh").text).toBe("公开信息完整，实际调用还没有公开练习结果。");
    expect(verdict(scored(90, ["versions"]), "zh").level).toBe("go");
    expect(verdict(scored(89, ["versions"]), "zh").level).toBe("ok");
    expect(verdict(scored(60), "en").text).toBe("Public information is available. See the checks for details.");
    expect(verdict(scored(59, ["docs"]), "zh")).toEqual({
      level: "look",
      text: "装之前多看一眼：公开信息偏少，缺使用说明。",
    });
  });

  it("public vulnerability records, no longer maintained, no package or an unpublished version come before the score", () => {
    const bi = [
      { via: { type: "npm" }, vulnerabilities: { count: 0 } },
      { via: { type: "pypi" }, vulnerabilities: { count: 3 } },
    ];
    expect(verdict(scored(100, [], { before_install: bi }), "zh")).toEqual({
      level: "look",
      text: "装之前多看一眼：它的一种安装方式所写的版本有 3 条公开的漏洞记录，实际调用还没有公开练习结果。",
    });
    expect(verdict(scored(100, [], { before_install: [{ vulnerabilities: { count: 1 } }] }), "en").text).toBe(
      "Take a closer look before installing: the version it lists has 1 public vulnerability record, and there are no public exercise results for actual tool calls yet.",
    );
    expect(
      verdict(
        scored(100, [], { before_install: [{ vulnerabilities: { count: "9" } }, { vulnerabilities: null }] as never }),
        "zh",
      ).level,
    ).toBe("go"); // unreadable counts are not counted
    expect(verdict(scored(95, ["active"]), "zh")).toEqual({
      level: "look",
      text: "装之前多看一眼：它已被标为不再维护，实际调用还没有公开练习结果。",
    });
    expect(verdict(scored(90, ["version_match"]), "zh")).toEqual({
      level: "look",
      text: "装之前多看一眼：没能核实它所写的版本已经正式发布，实际调用还没有公开练习结果。",
    });
    expect(verdict(scored(90, ["distribution"]), "en").level).toBe("look");
  });

  it("known facts are said even before there is a score", () => {
    expect(verdict(scored(null, [], { before_install: [{ vulnerabilities: { count: 3 } }] }), "zh").level).toBe("look");
    expect(verdict(scored(null, ["active"]), "en").level).toBe("look");
  });

  it("a partly met check is named as missing, never 'still being checked'", () => {
    const k = scored(97);
    k.report!.status!.recent = "partial:7";
    expect(verdict(k, "zh").text).toBe("公开信息缺少最近半年的更新，实际调用还没有公开练习结果。");
    k.report!.status!.security = "unknown";
    k.report!.pending = 5;
    expect(verdict(k, "zh").text).toBe("公开信息缺少最近半年的更新，还有几项在核对，实际调用还没有公开练习结果。");
    expect(verdict(k, "en").text).not.toContain("only");
  });

  it("a withdrawn listing is still said when only the score file is at hand", () => {
    for (const reg of ["deleted", "deprecated"]) {
      const k = scored(95, ["active"], { registry_status: reg } as never);
      k.facts!.registry_status = "";
      expect(verdict(k, "zh").level).toBe("stop");
    }
  });

  it("says 'complete' only when every check that applies has passed", () => {
    const k = scored(99);
    k.report!.status!.security = "pending";
    expect(verdict(k, "zh").text).toBe("还有几项在核对，实际调用还没有公开练习结果。");
    k.report!.status!.security = "na";
    expect(verdict(k, "zh").text).toBe("公开信息完整，实际调用还没有公开练习结果。");
    k.report!.pending = 5;
    expect(complete(k.report)).toBe(false);
    expect(verdict(k, "zh").text).toBe("还有几项在核对，实际调用还没有公开练习结果。");
  });

  it("a withdrawn server is never 'good to install', whatever its score", () => {
    for (const reg of ["deprecated", "deleted"])
      for (const v of both(scored(100, [], {}, reg))) expect(v.level).toBe("stop");
  });

  it("no score, several matches or no match: says so plainly, never a yes", () => {
    for (const v of both(scored(null))) expect(v.level).toBe("wait");
    const base = { query: "q", candidates: [] };
    for (const v of both({ ...base, status: "unscored", facts: scored(1).facts })) expect(v.level).toBe("wait");
    for (const v of both({ ...base, status: "ambiguous" })) expect(v.level).toBe("pick");
    const one = { ...base, status: "ambiguous" as const, partial: true, candidates: [scored(1).facts!] };
    expect(verdict(one, "zh").text).toBe("没有完全对上的，可能是下面这个，点一下就出结论。");
    expect(verdict({ ...one, candidates: [scored(1).facts!, scored(2).facts!] }, "en").text).toContain("one of these");
    expect(verdict({ ...base, status: "not_found" }, "zh").text).toBe(
      "这次没查到它，可以换成完整名字或链接再试；装之前自己多看一眼。",
    );
    for (const reg of ["deprecated", "deleted"])
      expect(
        verdict({ ...base, status: "unscored", facts: { ...scored(1).facts!, registry_status: reg } }, "zh").level,
      ).toBe("stop");
    expect(verdict({ ...base, status: "not_found", tooLong: true }, "zh").text).toContain("太长");
    expect(verdict({ ...base, status: "not_found", limited: true }, "en").text).toContain("try again");
  });

  it("never uses a scoring term a first-time reader would not know", () => {
    const cases: Check[] = [
      scored(100),
      scored(94, ["security"]),
      scored(70, ["ownership", "namespace", "version_match"]),
      scored(40, ["distribution", "setup"]),
      scored(40, ["docs", "setup"]),
      scored(null),
      scored(95, ["active"]),
      scored(100, [], {}, "deprecated"),
    ];
    for (const k of cases)
      for (const v of both(k)) expect(v.text).not.toMatch(/Registry|namespace|OSV|tier|score|命名空间|分/);
  });
});

describe("what an answer repeats back never holds a key", () => {
  const leaks = [
    "mcp.example.com/sse?key=TEST_ONLY",
    "Authorization:TEST_ONLY",
    "--header=Authorization:TEST_ONLY",
    "Bearer TEST_ONLY",
    "bearer TEST_ONLY",
    'npx example -HAuthorization:"Bearer TEST_ONLY"',
    "npx example --header-token TEST_ONLY",
    '"Authorization: token TEST_ONLY"',
    "127.0.0.1:8080?key=TEST_ONLY",
    '"mcp.example.com?key=TEST_ONLY"',
    "npx example --auth Bearer TEST_ONLY",
    "npx example --api_key TEST_ONLY",
    "https://u:TEST_ONLY@x.example/mcp",
    "--oauth2-token=TEST_ONLY",
    "u:TEST_ONLY@x.example/mcp",
    '"TOKEN=abc"TEST_ONLY',
    '--token="TEST_ONLY',
    "mcp.example.com/token/TEST_ONLY?client=example",
    "https://mcp.example.com/token/TEST_ONLY",
    "u:TEST_ONLY@127.0.0.1:8080/mcp",
    "u:TEST_ONLY@localhost:8080/mcp",
    "mcp.example.com/token/TEST_ONLY",
    "https://mcp.example.com/o'brien/TEST_ONLY",
    "//u:TEST_ONLY@localhost:8080/mcp",
    "//u:TEST_ONLY@mcp.example.com/mcp",
    "mcp.example.com/o'brien/TEST_ONLY",
    "//mcp.example.com/o'brien/TEST_ONLY",
    "https://github.com/owner/repo/o'brien/TEST_ONLY",
    "https://github.com:8443/token/TEST_ONLY",
    "PASSWORD=p:a@test.only",
    "--token=p:a@test.only",
    "localhost/TEST_ONLY",
    "127.0.0.1/TEST_ONLY/sse",
    "localhost:8080/TEST_ONLY",
  ];
  it("in the echo and in the cleaned text", () => {
    for (const c of leaks) {
      const e = echoOf(c, parseTarget(c));
      expect(e, c).not.toContain("TEST_ONLY");
      expect(e, c).not.toContain("test.only");
    }
    expect(echoOf("Basic Memory", parseTarget("Basic Memory"))).toBe("Basic Memory"); // a name stays a name
    expect(echoOf("https://one.example?email=test@two.example", parseTarget("x"))).toBe("https://one.example"); // the host is never swapped
    for (const ok of [
      "com.stripe/mcp",
      "@playwright/mcp@1.0",
      "https://github.com/github/github-mcp-server",
      "pip==1.0",
      "stripe",
    ])
      expect(echoOf(ok, parseTarget(ok))).toBe(ok);
  });
  it("when the lookup files are missing: no key in the answer, and only a Registry-name shape is read as a file address", async () => {
    const asked: string[] = [];
    const c = {
      check: async () => {
        throw new NotFound("lookup");
      },
      page: (n: string) => `https://synthfide.com/mcp/s/${n}/`,
      cardUrl: () => undefined,
      report: async (q: string) => {
        asked.push(q);
        throw new NotFound(q);
      },
      search: async () => [],
      index: async () => ({ rows: [], byName: new Map() }),
    } as unknown as ScoreClient;
    for (const t of leaks) {
      const out = checkResult(c, await locateTarget(c, t), "en").structuredContent;
      expect(JSON.stringify(out), t).not.toContain("TEST_ONLY");
    }
    expect(
      echoOf("https://github.com/github/github-mcp-server", parseTarget("https://github.com/github/github-mcp-server")),
    ).toBe("https://github.com/github/github-mcp-server");
    expect(echoOf("io.github.github/github-mcp-server", parseTarget("io.github.github/github-mcp-server"))).toBe(
      "io.github.github/github-mcp-server",
    );
    for (const t of ["mcp.example.com/token/TEST_ONLY", "a.example/TEST_ONLY"]) await locateTarget(c, t); // name-shaped, but not in the index
    expect(asked).toEqual([]); // nothing unconfirmed reaches a file address
  });
});

describe("without the lookup files, a link, host or word never gets one server's install answer", () => {
  it("a single loose match is offered to pick, not answered", async () => {
    const one = {
      name: "io.example/different",
      title: "Importer for mcp.example.com",
      score: 96,
      passed: 12,
      total: 12,
    };
    const c = {
      check: async () => {
        throw new NotFound("lookup");
      },
      page: (n: string) => `https://synthfide.com/mcp/s/${n}/`,
      cardUrl: () => undefined,
      report: async () => ({ name: one.name, score: 96, status: {} }),
      resolve: async () => ({ report: { name: one.name, score: 96, status: {} }, matches: [] }),
      search: async () => [one],
      index: async () => ({ rows: [], byName: new Map([[one.name, [one]]]) }),
    } as unknown as ScoreClient;
    for (const t of ["mcp.example.com?key=TEST_ONLY", "mcp.example.com", "importer", "mcp.example.com/x"]) {
      const out = checkResult(c, await locateTarget(c, t), "zh").structuredContent as {
        status: string;
        verdict_level: string;
      };
      expect([out.status, out.verdict_level], t).toEqual(["ambiguous", "pick"]);
    }
    expect((await locateTarget(c, "io.example/different")).status).toBe("scored"); // the exact name, confirmed in the index
    const twins = [
      { name: "io.github.ddter/roamdial", title: "", score: 50 },
      { name: "io.github.DDTER/roamdial", title: "", score: 90 },
    ];
    const read: string[] = [];
    const many = [
      twins[0],
      ...Array.from({ length: 9 }, (_, i) => ({ name: `io.github.ddter/roamdial-${i}`, title: "", score: 70 })),
      twins[1],
    ];
    expect(many.slice(0, 10).filter((h) => h.name.toLowerCase() === "io.github.ddter/roamdial")).toHaveLength(1); // only one twin in the first ten
    const c2 = {
      ...c,
      check: c.check,
      report: async (n: string) => {
        read.push(n);
        return { name: n, score: 90, status: {} };
      },
      search: async () => many.slice(0, 10),
      index: async () => ({ rows: [], byName: new Map([["io.github.ddter/roamdial", twins]]) }),
    } as unknown as ScoreClient; // the second twin is past the first 10 search results
    expect((await locateTarget(c2, "io.github.Ddter/roamdial")).status).toBe("ambiguous"); // names that differ only by case: the user picks
    expect(read).toEqual([]);
    expect((await locateTarget(c2, "io.github.DDTER/roamdial")).status).toBe("scored");
    expect((await locateTarget(c, "npx foo", { oneWord: true })).status).toBe("ambiguous"); // a command is never a search word, on the score card either
  });
});
