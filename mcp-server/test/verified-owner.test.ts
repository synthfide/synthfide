// Someone who only says they own a server is never recorded as its owner: the compiler refuses it.
// 只是自称的主人记不进账本：类型检查当场拦住。
import { expect, it } from "vitest";
import ts from "typescript";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const src = fileURLToPath(new URL("../src/", import.meta.url));

/** The mistakes the compiler finds in each piece of code, written as files next to claim.ts. */
function mistakes(pieces: Record<string, string>): Record<string, string[]> {
  const head = `import { checkFile, settle, type Deps, type Entry } from "./claim.js";
    import { VerifiedOwner } from "./verified-owner.js";
    declare const d: Deps, e: Entry;
    const claimed = { kind: "github", owner_key: "github:1", repo_key: "repo:1", repo_id: 1, owner_id: 1, evidence: "", label: "me" } as const;
    export async function go() { const check = await checkFile(d, e);`;
  const files = new Map(Object.entries(pieces).map(([name, code]) => [join(src, `${name}.ts`), `${head} ${code} }`]));
  const options: ts.CompilerOptions = {
    strict: true,
    noEmit: true,
    skipLibCheck: true,
    target: ts.ScriptTarget.ES2022,
    module: ts.ModuleKind.NodeNext,
    moduleResolution: ts.ModuleResolutionKind.NodeNext,
  };
  const host = ts.createCompilerHost(options);
  const { getSourceFile, fileExists } = host;
  const key = (f: string) => join(f);
  host.fileExists = (f) => files.has(key(f)) || fileExists(f);
  host.getSourceFile = (f, ...rest) =>
    files.has(key(f)) ? ts.createSourceFile(f, files.get(key(f))!, ts.ScriptTarget.ES2022) : getSourceFile(f, ...rest);
  const program = ts.createProgram([...files.keys()], options, host);
  return Object.fromEntries(
    [...files.keys()].map((f, i) => [
      Object.keys(pieces)[i],
      program
        .getSemanticDiagnostics(program.getSourceFile(f))
        .map((x) => ts.flattenDiagnosticMessageText(x.messageText, "\n")),
    ]),
  );
}

it("only an owner proved by a check can be recorded", () => {
  const record = (id: string) => `await settle(d, e.name, "file", ${id}, "web", true);`;
  const found = mistakes({
    zz_proved: `if (check.ok) ${record("check.id")}`,
    zz_claimed: record("claimed"),
    zz_unchecked: record("check.id"),
    zz_edited: `if (check.ok) ${record('{ ...check.id, owner_key: "github:2" }')}`,
    zz_changed: `if (check.ok) check.id.owner_key = "github:2";`,
    zz_made: `new VerifiedOwner("github", "github:1", "repo:1", 1, 1, "", "me");`,
  });
  expect(found.zz_proved).toEqual([]);
  for (const name of ["zz_claimed", "zz_edited"]) expect(found[name].join(), name).toMatch(/VerifiedOwner/);
  expect(found.zz_unchecked.join()).toMatch(/'id' does not exist/);
  expect(found.zz_changed.join()).toMatch(/read-only/);
  expect(found.zz_made.join()).toMatch(/private/);
}, 30_000);
