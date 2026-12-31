// Exercise both publishers with the browser's URL resolution and script order.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const { host, patterns, staticFirst, pages, directory, search } = JSON.parse(readFileSync(0, "utf8"));

// The old directory script binds these controls unconditionally and only knows #q.
const oldDirectory =
  '(function(){var b=document.querySelector("header .menu"),h=b.closest("header");' +
  'b.addEventListener("click",function(){var o=h.classList.toggle("open");b.setAttribute("aria-expanded",o)});' +
  'document.querySelectorAll("[data-fb-open]").forEach(a=>a.addEventListener("click",function(){}))})();';

// Cached homes have their own controls and a versioned, deferred lookup script.
function cachedHome(root) {
  return (
    '<script defer src="' +
    root +
    'mcp/mcp.js?v=274109c7c7" data-search-only></script>' +
    '<script>const b=document.querySelector("header .menu");' +
    'b.addEventListener("click",()=>b.setAttribute("aria-expanded",b.closest("header").classList.toggle("open")));' +
    'document.querySelector("[data-fb-open]").addEventListener("click",function(){})</script>'
  );
}

function onStatic(url) {
  // Exact routes include the query. Other requests fall through to the site's host/*.
  return patterns.includes(url.host + url.pathname + url.search);
}
function element() {
  return {
    dataset: {},
    events: {},
    children: [],
    value: "",
    setAttribute(k, v) {
      this[k] = String(v);
    },
    addEventListener(k, fn) {
      (this.events[k] ??= []).push(fn);
    },
    emit(k) {
      for (const fn of this.events[k] || []) fn({ preventDefault() {} });
    },
    appendChild(child) {
      this.children.push(child);
      return child;
    },
  };
}

async function load(path) {
  const url = new URL("https://" + host + "/" + path),
    root = path ? "../" : "./";
  assert.ok(onStatic(url));
  const html = staticFirst ? pages[path] : cachedHome(root);
  const scripts = [],
    targets = [],
    menu = element(),
    feedback = element(),
    form = element(),
    submit = element();
  const ids = { hq: element(), hsug: element(), hv: element(), examples: element(), "search-help": element() };
  ids.hq.disabled = submit.disabled = true;
  let open = false;
  menu.closest = () => ({ classList: { toggle: () => (open = !open) } });
  form.dataset.root = root;
  form.querySelectorAll = (s) => (s === 'button[type="submit"]' ? [submit] : []);
  // The line about the Explorer plan, on the home page while mcp-server/keys/explorer.json says it is open.
  const until = element();
  until.dataset.until = "9999-12-31T00:00:00Z";
  const document = {
    ...element(),
    documentElement: { lang: path ? "zh-CN" : "en", classList: { add() {} } },
    getElementById: (id) => ids[id],
    createElement: element,
    querySelector: (s) =>
      ({ ".hsearch": form, "header .menu": menu, "[data-fb-open]": feedback, "#getid p": until })[s],
    querySelectorAll: (s) => (s === "[data-fb-open]" ? [feedback] : []),
    head: { appendChild: (s) => (external(s.src, "") ? s.onload() : s.onerror()) },
  };
  const context = vm.createContext({
    document,
    navigator: {},
    matchMedia: () => ({ matches: false }),
    location: url,
    URLSearchParams,
    clearTimeout,
    setTimeout,
    addEventListener() {},
    async fetch(u, init) {
      if (u.endsWith("/check")) targets.push(JSON.parse(init.body).target);
      return { ok: true, json: async () => ({ verdict: "Complete." }) };
    },
  });
  context.window = context;
  function external(src, attrs) {
    const request = new URL(src, url);
    const fromStatic = onStatic(request);
    scripts.push([request.href, fromStatic ? "static" : "site"]);
    const current = fromStatic === staticFirst;
    const code =
      request.pathname === "/mcp/mcp.js"
        ? current
          ? directory
          : oldDirectory
        : request.pathname === "/assets/search.js" && current
          ? search
          : null;
    document.currentScript = { hasAttribute: (k) => attrs.includes(k) };
    if (code) vm.runInContext(code, context);
    return !!code;
  }
  const deferred = [];
  for (const [, attrs, code] of html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)) {
    if (attrs.includes("application/ld+json")) continue;
    const src = attrs.match(/src="([^"]+)"/)?.[1];
    if (!src) vm.runInContext(code, context);
    else if (attrs.includes("defer")) deferred.push(() => external(src, attrs));
    else external(src, attrs);
  }
  deferred.forEach((run) => run());
  document.emit("DOMContentLoaded");
  const states = [1, 2].map(() => {
    menu.emit("click");
    return menu["aria-expanded"];
  });
  const enabled = !ids.hq.disabled && !submit.disabled;
  ids.hq.value = "npx demo";
  if (enabled) form.emit("submit");
  await new Promise((resolve) => setImmediate(resolve));
  return { path, scripts, enabled, targets, menu: states, feedback: feedback.events.click?.length };
}

for (const file of ["mcp/mcp.js", "assets/search.js"]) {
  const url = new URL("https://" + host + "/" + file);
  assert.ok(onStatic(url));
  url.search = "?v=1234567890";
  assert.ok(!onStatic(url));
}
console.log(JSON.stringify(await Promise.all(["", "zh/"].map(load))));
