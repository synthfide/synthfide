// Rules for mistakes this project has made more than once. Run them with check.mjs, which knows the older places.
// 只收录本项目反复出现过的错误。用 check.mjs 运行，它认得旧的位置。
import { createHash } from "node:crypto";
import parser from "@typescript-eslint/parser";
import plugin from "@typescript-eslint/eslint-plugin";
import { hot } from "./hot.mjs";
import { SCRIPTS, pageCode } from "./page-code.mjs";

const LATER =
  /^\s*(?:(?:待补|待处理|待定|以后再|todo|fixme|tbd|to be (?:done|decided)).*|(?:占位符?|placeholder)[\s.。!！*]*)$/is;

/** `ignore:` and a few words: three Chinese characters or eight letters, and no "later". handled_errors.py asks for the same. */
const explains = (comment) => {
  const reason = /^[\s*]*ignore:(.*)/s.exec(comment)?.[1] ?? "";
  if (LATER.test(reason)) return false;
  return /(?:\p{Script=Han}.*){3}/su.test(reason) || (reason.match(/[a-z]/gi)?.length ?? 0) >= 8;
};

/** The names of the functions, methods and classes around a place, and the calls it is handed to, so the same code elsewhere is another place. */
const scope = (node, source) => {
  const names = [];
  for (let n = node.parent; n; n = n.parent) {
    const name = n.id ?? (n.type === "MethodDefinition" || n.type === "Property" ? n.key : null);
    if (name) names.unshift(name.name ?? name.value ?? "");
    else if (n.type === "ArrowFunctionExpression" || n.type === "FunctionExpression") {
      const call = n.parent.type === "CallExpression" && n.parent;
      if (call)
        names.unshift([call.callee, ...call.arguments.filter((a) => a !== n)].map((a) => source.getText(a)).join(" "));
    }
  }
  return names.join(".");
};

/** Nothing in it: missing, null, undefined, false, 0, "", [] or {}. */
const nothing = (n) =>
  !n ||
  (n.type === "Literal" && !n.value && !n.regex) ||
  (n.type === "Identifier" && n.name === "undefined") ||
  (n.type === "UnaryExpression" && n.operator === "void" && ["Literal", "Identifier"].includes(n.argument.type)) ||
  (n.type === "ArrayExpression" && !n.elements.length) ||
  (n.type === "ObjectExpression" && !n.properties.length);

/** The error is dropped: an empty block, or one that only gives back nothing. */
const drops = (body) =>
  body.type !== "BlockStatement"
    ? nothing(body)
    : body.body.every(
        (s) =>
          s.type === "EmptyStatement" ||
          (s.type === "ExpressionStatement" && nothing(s.expression)) ||
          (s.type === "ReturnStatement" && nothing(s.argument)) ||
          ((s.type === "ContinueStatement" || s.type === "BreakStatement") && !s.label),
      );

const handled = {
  meta: {
    type: "problem",
    schema: [],
    messages: {
      silent:
        "This error disappears silently. Log it (without personal data), throw it, or say why it is safe: // ignore: reason [{{key}}]",
    },
  },
  create(context) {
    const source = context.sourceCode;
    const check = (body, whole, from) => {
      if (!body || !drops(body)) return;
      const comments = source.getCommentsInside(whole).filter((c) => c.range[0] >= from.range[0]);
      // A reason may also follow the statement, on the line where it ends. / 理由也可以写在这一句后面，同一行。
      const end = whole.range[1];
      const after = source
        .getAllComments()
        .filter((c) => c.range[0] >= end && /^[ \t;,)\]}]*$/.test(source.text.slice(end, c.range[0])));
      if ([...comments, ...after].some((c) => explains(c.value))) return;
      const place = `${scope(whole, source)} ${source.getText(whole)}`.replace(/\s+/g, " ");
      const key = createHash("sha256").update(place).digest("hex").slice(0, 12);
      context.report({ node: body, messageId: "silent", data: { key } });
    };
    return {
      CatchClause: (node) => check(node.body, node.parent, node.body),
      CallExpression(node) {
        const { callee, arguments: args } = node;
        if (callee.type !== "MemberExpression") return;
        const name = callee.computed ? callee.property.value : callee.property.name;
        const handler = name === "catch" ? args[0] : name === "then" ? args[1] : null;
        if (handler?.type === "ArrowFunctionExpression" || handler?.type === "FunctionExpression")
          check(handler.body, node, handler);
      },
    };
  },
};

export default [
  { ignores: ["**/*.generated.ts", "**/dist/**", "**/node_modules/**"] },
  {
    files: ["**/*.{js,mjs,cjs,ts}"],
    languageOptions: { parser },
    linterOptions: { reportUnusedDisableDirectives: "off" },
    plugins: { ts: plugin, synthfide: { rules: { "handled-errors": handled } } },
    rules: {
      "ts/no-unused-vars": ["error", { args: "none", caughtErrors: "none", ignoreRestSiblings: true }],
      "synthfide/handled-errors": "error",
    },
  },
  {
    // Only claim.ts proves who owns a server, so only it makes a VerifiedOwner (mcp-server/src/verified-owner.ts).
    files: ["mcp-server/src/**/*.ts"],
    ignores: ["mcp-server/src/verified-owner.ts"],
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          selector: ":matches(TSAsExpression, TSTypeAssertion) TSTypeReference > Identifier[name='VerifiedOwner']",
          message:
            "A cast does not prove who the owner is. Call a check in claim.ts (checkFile, checkDns, checkGist, checkLogin) and use the id it returns. / 强转不等于核实过主人，请调用 claim.ts 的核实函数，用它返回的 id。",
        },
      ],
    },
  },
  {
    files: ["mcp-server/src/**/*.ts"],
    ignores: ["mcp-server/src/verified-owner.ts", "mcp-server/src/claim.ts"],
    rules: {
      "ts/no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: ["**/verified-owner.js"],
              allowTypeImports: true,
              message:
                "Only claim.ts makes a VerifiedOwner, after a check. Use import type here, and get the owner from a check in claim.ts. / 只有 claim.ts 核实之后才能生成 VerifiedOwner；这里请用 import type，主人从 claim.ts 的核实函数取。",
            },
          ],
        },
      ],
    },
  },
  {
    // Browser code loads only browser code (page-code.mjs). / 网页代码只载入网页代码。
    files: SCRIPTS,
    languageOptions: { parser },
    linterOptions: { reportUnusedDisableDirectives: "off" },
    plugins: { page: { rules: { "browser-only": pageCode } } },
    rules: { "page/browser-only": "error" },
  },
  hot,
];
