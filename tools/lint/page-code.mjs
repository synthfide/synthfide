// Browser code and server code stay apart. The page folders are published as they are, so their scripts load only files
// next to them, and only files a page uses are kept there. The server may use a page's rules, not the other way round.
// 网页代码和服务器代码分开。网页文件夹会原样公开，所以里面的脚本只能载入同一文件夹的文件，也只放网页用到的文件。
// 服务器可以用网页里的规则，反过来不行。
import { statSync } from "node:fs";
import { basename, dirname, join, posix, relative } from "node:path";
import { parseForESLint } from "@typescript-eslint/parser";

/** Scripts the browser runs. The pages under owner/ keep theirs as .txt. */
export const SCRIPTS = ["mcp-server/{rooms,owner}/page/*.{js,txt}", "assets/**/*.js", "mcp-score/static/**/*.js"];
const PAGE = /^mcp-server\/(rooms|owner)\/page\//;

/** Folders that are published whole, and what may be in them. */
const PUBLIC = [
  [PAGE, /\.(html|css|js|txt|webp|png|jpe?g|svg|ico|mp3|woff2)$|\/page\/package\.json$/],
  [/^mcp-server\/owner\/pictures\//, /\.(webp|png|jpe?g|svg|ico|woff2)$|\/(_headers|_redirects|LICENSE[\w-]*\.txt)$/],
];

/** Scripts from other sites that a page may run. */
const OUTSIDE = ["https://challenges.cloudflare.com/turnstile/"];
/** The addresses each folder is published at. */
const ADDRESSES = [
  [/^mcp-server\/owner\/page\//, ["/", "/space"]],
  [/^mcp-server\/rooms\/page\//, ["/space"]],
  [/^assets\//, ["/assets"]],
  [/^mcp-score\/static\//, ["/mcp"]],
];
const SERVER = ["process", "Buffer", "__dirname", "__filename"];

/** Paths count from the repository's folder. */
export const isFile = (f) => statSync(f, { throwIfNoEntry: false })?.isFile() ?? false;
const NEAR = "Browser code loads only files in its own folder / 网页代码只能载入同一文件夹里的文件";

/** Why this script may not be loaded, or null. `packages`: a bare name is a package (import, require), not a file. */
export function wrong(from, ref, { packages = false, exists = isFile } = {}) {
  const no = `${NEAR}: "${ref}"`;
  if (OUTSIDE.some((site) => ref.startsWith(site))) return null;
  if (/^([a-z]+:|\/\/)/i.test(ref) || (packages && !/^[./]/.test(ref))) return no;
  let name = posix.normalize(ref.replace(/[?#].*$/, ""));
  if (name.startsWith("/")) {
    const at = ADDRESSES.find(([folder]) => folder.test(from))?.[1] ?? [];
    if (!at.includes(posix.dirname(name))) return no;
    name = basename(name);
  }
  if (name.includes("/") || name === "..") return no;
  const file = join(dirname(from), name);
  return [file, `${file}.js`, file.replace(/\.js$/, ".txt")].some((f) => exists(f)) ? null : no;
}

/** Files that would be published by being in the wrong folder. */
export const published = (files) =>
  files
    .filter((f) => PUBLIC.some(([folder, kinds]) => folder.test(f) && !kinds.test(f)))
    .map((file) => ({
      file,
      line: 1,
      key: "public-file",
      message:
        "Everything in this folder is published. Keep server code, settings and notes out of it. / 这个文件夹里的东西都会公开，服务器代码、设置和笔记不要放进来。",
    }));

/** The script tags in a piece of HTML. A comment is skipped, but not one inside a script, which still runs. */
const scripts = (html) =>
  [...html.matchAll(/<!--[\s\S]*?-->|<script\b((?:"[^"]*"|'[^']*'|[^>"'])*)>(?:([\s\S]*?)<\/script)?/gi)]
    .filter((m) => m[1] !== undefined)
    .map((m) => {
      const attribute = (name) =>
        new RegExp(`(?:^|\\s)${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)'|([^\\s"'>]+))`, "i")
          .exec(m[1])
          ?.slice(1)
          .find((v) => v);
      const line = html.slice(0, m.index).split("\n").length;
      return { line, src: attribute("src"), type: attribute("type") ?? "", body: m[2] ?? "" };
    });

/** Server files that add script tags to a page before they send it (owner/space.mjs). try.mjs is for trying it at home. */
export const addsTags = (f) => /^mcp-server\/(rooms|owner)\/[^/]+\.mjs$/.test(f) && f !== "mcp-server/rooms/try.mjs";
const ROOM = "mcp-server/rooms/page/index.html";
/** The server sends owner/page/space.txt under this name; it is no file in the room's folder. */
const SENT = "account.js";
/** The texts written in a script, each whole and with its line. Comments and other code are left out. */
function texts(code) {
  const found = [];
  let open = 0; // how many templates we are inside: `a ${ `b` } c`
  for (const { type, value, loc } of parseForESLint(code, { tokens: true, loc: true, range: true }).ast.tokens) {
    if (type !== "String" && type !== "Template") continue;
    if (open) found.at(-1).text += value;
    else found.push({ text: value, line: loc.start.line });
    if (type === "Template") open += (value.startsWith("`") ? 1 : 0) - (value.endsWith("`") ? 1 : 0);
  }
  return found;
}

/** Scripts in a page folder that no page loads, followed from the pages' HTML. `read` gives a file's text. */
export function unused(files, read) {
  const waiting = files.filter((f) => PAGE.test(f) && /\.(js|txt)$/.test(f));
  const named = (folder, text) => {
    const names = new Set(text.replace(/(https?:)?\/\/[^\s"'`]+/g, "").split(/[\s"'`/?#,;]+/));
    return (f) => dirname(f) === folder && names.has(basename(f).replace(/\.txt$/, ".js"));
  };
  const next = files
    .filter((f) => PAGE.test(f) && f.endsWith(".html"))
    .map((f) => named(dirname(f), read(f).replace(/<!--[\s\S]*?-->/g, "")));
  for (const f of files.filter(addsTags))
    next.push(
      named(
        dirname(ROOM),
        texts(read(f))
          .flatMap((t) => scripts(t.text))
          .map((s) => s.src ?? "")
          .filter((src) => src !== SENT)
          .join(" "),
      ),
    );
  while (next.length) {
    const loads = next.pop();
    for (const f of waiting.filter(loads)) {
      waiting.splice(waiting.indexOf(f), 1);
      next.push(
        named(
          dirname(f),
          texts(read(f))
            .map((t) => t.text)
            .join(" "),
        ),
      );
    }
  }
  return waiting
    .filter((f) => f.endsWith(".js"))
    .map((file) => ({
      file,
      line: 1,
      key: "not-a-page-script",
      message:
        "No page loads this script, but it is published here. Move server code out of the page folder. / 没有网页载入这个脚本，放在这里却会公开。服务器代码请移出网页文件夹。",
    }));
}

/** Scripts a page's HTML loads, and scripts written into it. A server file's tags go into the room's page. */
export function tags(file, content, options) {
  const server = !PAGE.test(file);
  const parts = server ? texts(content) : [{ text: content, line: 1 }];
  return parts.flatMap((part) =>
    scripts(part.text).flatMap(({ line, src, type, body }) => {
      const at = { file, line: part.line + line - 1 };
      if (src) {
        const message = server && src === SENT ? null : wrong(server ? ROOM : file, src, options);
        return message ? [{ ...at, key: `script ${src}`, message }] : [];
      }
      if (!body.trim() || /json/i.test(type)) return [];
      const message =
        "Put this script in its own file, where it is checked / 请把这段脚本放进单独的文件，那里才会被检查";
      return [{ ...at, key: "script in html", message }];
    }),
  );
}

/** A text written out in the code. Of `x.js?v=${v}` or "x.js?v=" + v the part before the ? is enough. */
const text = (node) => {
  if (node?.type === "Literal") return typeof node.value === "string" ? node.value : null;
  const start =
    node?.type === "TemplateLiteral"
      ? node.quasis[0].value.cooked
      : node?.type === "BinaryExpression" && node.operator === "+"
        ? text(node.left)
        : null;
  return start !== null && (node.expressions?.length === 0 || /[?#]/.test(start)) ? start : null;
};
const named = (node) =>
  node.type === "Identifier"
    ? node.name
    : node.type === "MemberExpression"
      ? (text(node.property) ?? (node.computed ? "" : node.property.name))
      : "";
/** A script by its name, as a script tag's src would have it. */
const isScript = (ref) => /\.([cm]?js|ts)([?#].*)?$/.test(ref ?? "");

export const pageCode = {
  meta: { type: "problem", schema: [], messages: { apart: "{{why}}" } },
  create(context) {
    const seen = new Set();
    const file = relative(context.cwd, context.filename).replaceAll("\\", "/");
    const exists = (f) => isFile(join(context.cwd, f));
    const report = (node, why) => {
      if (!why || seen.has(node)) return;
      seen.add(node);
      context.report({ node, messageId: "apart", data: { why } });
    };
    const load = (node, call, packages) => {
      const ref = text(node);
      if (ref === null)
        report(node ?? call, "Write the file's name out, so it can be checked / 直接写出文件名，这样才能检查");
      else {
        while (node.type === "BinaryExpression") node = node.left; // the same text is one problem, however it is found
        report(node, wrong(file, ref, { packages, exists }));
      }
    };
    const from = (node) => node.source && load(node.source, node, true);
    const src = (node, tag = false) =>
      (isScript(text(node)) || (tag && text(node) !== null)) && load(node, node, false);
    const isTag = (call) =>
      call?.type === "CallExpression" && call.arguments.some((a) => text(a) === "script" || isTag(a));
    /** A variable that holds a script tag: const s = document.createElement("script"). */
    const holdsTag = (node) => {
      if (node.type !== "Identifier") return isTag(node);
      for (let scope = context.sourceCode.getScope(node); scope; scope = scope.upper) {
        const variable = scope.set.get(node.name);
        if (variable) return variable.defs.some((d) => isTag(d.node.init));
      }
      return false;
    };
    // A script's name can wait in a list or a variable before it is loaded, so a script in another folder counts anywhere.
    const elsewhere = (node) => /^\.\.\//.test(text(node) ?? "") && isScript(text(node)) && load(node, node, false);
    const isGlobal = (node) => node?.type === "Identifier" && /^(globalThis|window|self)$/.test(node.name);
    const serverOnly = (node, name) =>
      SERVER.includes(name) && report(node, `"${name}" exists only on the server / “${name}” 只在服务器上有`);
    return {
      ImportDeclaration: from,
      ExportNamedDeclaration: from,
      ExportAllDeclaration: from,
      ImportExpression: from,
      CallExpression(node) {
        const name = named(node.callee);
        if (name === "require" && node.callee.type === "Identifier") load(node.arguments[0], node, true);
        if (name === "importScripts") node.arguments.forEach((a) => load(a, node, false));
        if (name === "setAttribute" && text(node.arguments[0]) === "src")
          src(node.arguments[1], holdsTag(node.callee.object ?? node.callee));
      },
      NewExpression(node) {
        if (/^(Shared)?Worker$/.test(named(node.callee))) load(node.arguments[0], node, false);
      },
      AssignmentExpression(node) {
        if (named(node.left) === "src" && node.left.object) src(node.right, holdsTag(node.left.object));
      },
      Property(node) {
        if (node.parent.type === "ObjectPattern") {
          const whole = node.parent.parent;
          if (whole.type === "VariableDeclarator" && isGlobal(whole.init))
            serverOnly(node, text(node.key) ?? node.key.name);
        } else if ((text(node.key) ?? node.key.name) === "src") src(node.value, isTag(node.parent.parent));
      },
      Literal: elsewhere,
      TemplateLiteral: elsewhere,
      MemberExpression: (node) => isGlobal(node.object) && serverOnly(node, named(node)),
      "Program:exit"(node) {
        for (const { identifier } of context.sourceCode.getScope(node).through) serverOnly(identifier, identifier.name);
      },
    };
  },
};
