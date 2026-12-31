// A small set of rules for mistakes this project has made more than once. Known old places are listed in
// suppressions.json, so only new ones fail. / 只收录本项目反复出现过的错误；旧的列在 suppressions.json，只拦新增。
import parser from "@typescript-eslint/parser";
import plugin from "@typescript-eslint/eslint-plugin";

const handled = {
  meta: {
    type: "problem",
    schema: [],
    messages: {
      empty:
        "This error disappears silently. Log it (without personal data), throw it, or say why it is safe: // ignore: reason",
    },
  },
  create(context) {
    const check = (body) => {
      if (body?.type !== "BlockStatement" || body.body.length) return;
      const reason = context.sourceCode.getCommentsInside(body).some((c) => /\bignore:\s*\S.{9,}/.test(c.value));
      if (!reason) context.report({ node: body, messageId: "empty" });
    };
    const isFunction = (n) => n?.type === "ArrowFunctionExpression" || n?.type === "FunctionExpression";
    return {
      CatchClause: (node) => check(node.body),
      CallExpression(node) {
        const name = node.callee.type === "MemberExpression" && node.callee.property.name;
        const handler = name === "catch" ? node.arguments[0] : name === "then" ? node.arguments[1] : null;
        if (isFunction(handler)) check(handler.body);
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
];
