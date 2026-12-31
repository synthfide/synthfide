// *.hot.js, *.hot.mjs and *.hot.ts hold code that runs for every picture, so nothing in them may take new memory:
// clearing it can hold a picture up. Make lists and objects once, outside the functions, and fill them again each time.
// Only what is written in the file is seen, not what a function it calls does.
// 文件名带 .hot 的代码每一帧都跑，里面不能新占内存，因为清理内存可能让画面停一下。列表和对象在函数外面建一次，
// 每帧重复使用。只看得到文件里写的，看不到它调用的函数里面。
const MAKES = new Set(
  (
    "map filter flatMap flat slice splice concat split join match matchAll replace replaceAll substring substr trim padStart " +
    "padEnd repeat toString toFixed toPrecision toLowerCase toUpperCase toSorted toReversed toSpliced with entries keys " +
    "values bind clone cloneNode querySelectorAll getBoundingClientRect subarray toArray"
  ).split(" "),
);
const STATIC = {
  Object: "keys values entries fromEntries create getOwnPropertyNames",
  Array: "from of",
  JSON: "parse stringify",
  Promise: "resolve reject all allSettled race any",
};
const CALLS = new Set(["structuredClone", "String", "Array", "Object", "Symbol", "BigInt", "requestIdleCallback"]);
const isFunction = (n) => /^(ArrowFunctionExpression|FunctionExpression|FunctionDeclaration)$/.test(n.type);

/** Written as (() => {…})(), so it runs once where it stands. */
const runsAtOnce = (fn) =>
  fn.type !== "FunctionDeclaration" &&
  !fn.async &&
  !fn.generator &&
  fn.parent.type === "CallExpression" &&
  fn.parent.callee === fn;

/** Whether this place runs again and again: inside a function, other than those that run once as the file loads. */
const again = (node) => {
  for (let n = node.parent, from = node; n; from = n, n = n.parent) {
    if (isFunction(n) && !runsAtOnce(n)) return true;
    if (n.type === "PropertyDefinition" && n.value === from && !n.static) return true;
  }
  return false;
};
/** On the way to an error the game has stopped anyway. */
const failing = (node) => {
  for (let n = node.parent; n && !isFunction(n); n = n.parent) if (n.type === "ThrowStatement") return true;
  return false;
};

export const noAllocation = {
  meta: {
    type: "problem",
    schema: [],
    messages: {
      takes:
        "{{what}} takes new memory for every picture. Make it once outside the function and use it again. / {{what}} 每一帧都会新占内存，请在函数外面建一次，重复使用。",
    },
  },
  create(context) {
    const check = (what) => (node) => {
      if (again(node) && !failing(node)) context.report({ node, messageId: "takes", data: { what } });
    };
    const text = (n) => (n.type === "Literal" && typeof n.value === "string") || n.type === "TemplateLiteral";
    const joined = check("Joining text");
    const making = check("A function made here");
    return {
      ObjectExpression: check("{}"),
      ArrayExpression: check("[]"),
      NewExpression: check("new"),
      ClassExpression: check("class"),
      ClassDeclaration: check("class"),
      RestElement: check("..."),
      SpreadElement(node) {
        if (node.parent.type === "CallExpression") check("...")(node); // in {} and [] those are named already
      },
      ArrayPattern: check("Taking a list apart with [a, b] ="),
      TaggedTemplateExpression: check("A template"),
      TemplateLiteral(node) {
        if (node.expressions.length && node.parent.type !== "TaggedTemplateExpression") joined(node);
      },
      BinaryExpression(node) {
        if (node.operator === "+" && (text(node.left) || text(node.right))) joined(node);
      },
      AssignmentExpression(node) {
        if (node.operator === "+=" && text(node.right)) joined(node);
      },
      "Literal[regex]": check("/…/"),
      ImportExpression: check("import()"),
      AwaitExpression: check("await"),
      YieldExpression: check("yield"),
      ArrowFunctionExpression(node) {
        if (!runsAtOnce(node)) making(node);
      },
      FunctionExpression(node) {
        if (!runsAtOnce(node)) making(node);
      },
      FunctionDeclaration: making,
      CallExpression(node) {
        const { callee } = node;
        if (callee.type === "Identifier" && CALLS.has(callee.name)) return check(`${callee.name}()`)(node);
        if (callee.type !== "MemberExpression") return;
        const name = callee.computed ? callee.property.value : callee.property.name;
        const owner =
          callee.object.type === "Identifier" && Object.hasOwn(STATIC, callee.object.name) && callee.object.name;
        if (owner ? STATIC[owner].split(" ").includes(name) : MAKES.has(name)) check(`.${name}()`)(node);
      },
    };
  },
};

export const hot = {
  files: ["**/*.hot.{js,mjs,cjs,ts}"],
  plugins: { hot: { rules: { "no-allocation": noAllocation } } },
  rules: { "hot/no-allocation": "error" },
};
