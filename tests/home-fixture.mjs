import { readFileSync } from "node:fs";

// Raw form input, expected Registry name and lookup method in lookup_small.json.
export const knownQueries = [
  ...[
    "npm install @alice/pg",
    "npm i -g @alice/pg@latest",
    "npm add @alice/pg -g",
    "npm install --dev @alice/pg",
    "npm install @alice/pg --dev",
    "npm install --save-dev @alice/pg",
    "pnpm add @alice/pg",
    "pnpm add -w @alice/pg",
    "pnpm add @alice/pg -w",
    "pnpm -w add @alice/pg",
    "pnpm add --workspace-root @alice/pg",
    "pnpm add @alice/pg --workspace-root",
    "pnpm add --workspace @alice/pg",
    "yarn add -W @alice/pg",
    "yarn add @alice/pg",
    "yarn global add @alice/pg",
  ].map((q) => [q, "io.github.alice/pg", "npm package"]),
  ...["npm install -g fetch", "npm -g i fetch", "pnpm add --global fetch", "yarn add -D fetch"].map((q) => [
    q,
    "io.github.npmside/fetch",
    "npm package",
  ]),
  ...["pip install --user bob-old", "pip3 install -U bob-old", "pip3 install --user -U 'Bob_Old==1.0'"].map((q) => [
    q,
    "io.github.bob/old",
    "PyPI package",
  ]),
  ...["pip install fetch --user", "pip3 install --upgrade fetch", "fetch[cli]", "fetch>1", "fetch[cli]>=1"].map((q) => [
    q,
    "io.github.pyside/fetch",
    "PyPI package",
  ]),
  ...["#readme", "?tab=readme-ov-file", "?tab=readme-ov-file#installation"].map((s) => [
    "https://github.com/github/github-mcp-server" + s,
    "io.github.github/github-mcp-server",
    "GitHub repository",
  ]),
  ...[
    "",
    ":latest",
    ":2.3.0",
    ":v0.10.0",
    ":v0.10.0-rc.1",
    "@sha256:" + "ab".repeat(32),
    ":v0.10.0@sha256:" + "12".repeat(32),
  ].map((tag) => [
    "docker run -i --rm ghcr.io/github/github-mcp-server" + tag,
    "io.github.github/github-mcp-server",
    "container image",
  ]),
  [
    "docker run --name test_hooks.slack.com_mock ghcr.io/github/github-mcp-server:2.3.0",
    "io.github.github/github-mcp-server",
    "container image",
  ],
  ["com.demo/Foo", "com.demo/Foo", "Registry name"],
  ["com.demo/foo", "com.demo/foo", "Registry name"],
];

export const tick = () => new Promise((resolve) => setImmediate(resolve));
export function home(data = {}, lang = "en", search = "", only) {
  const html = readFileSync(new URL(lang === "en" ? "../index.html" : "../zh/index.html", import.meta.url), "utf8");
  const inline = html.match(/<script data-part="search">([\s\S]*?)<\/script>/)[1];
  function element(tag) {
    return {
      tag,
      children: [],
      listeners: {},
      value: "",
      hidden: true,
      setAttribute(k, v) {
        this[k] = v;
      },
      addEventListener(k, fn) {
        this.listeners[k] = fn;
      },
      emit(k, props = {}) {
        this.listeners[k]({ preventDefault() {}, ...props });
      },
      set textContent(s) {
        this.text = s;
        this.children = [];
      },
      get textContent() {
        return (this.text || "") + this.children.map((c) => c.textContent).join("");
      },
      get firstChild() {
        return this.children[0];
      },
      appendChild(c) {
        this.children.push(c);
        return c;
      },
      querySelectorAll() {
        return [];
      },
      focus() {},
    };
  }
  const form = element("form"),
    ids = { hq: element("input"), hsug: element("ul"), hv: element("div"), examples: element("div") };
  form.dataset = { root: html.match(/data-root="([^"]+)"/)[1], only };
  ids.hq.dataset = { en: html.match(/data-en="([^"]+)"/)[1], zh: html.match(/data-zh="([^"]+)"/)[1] };
  const toggle = element("button"),
    link = element("a");
  const doc = {
    ...element("document"),
    documentElement: { lang: lang === "zh" ? "zh-CN" : "en" },
    querySelectorAll: (s) => (s === "[data-set-lang]" ? [toggle] : s === ".lang a[hreflang]" ? [link] : []),
    querySelector: (s) => (s === ".hsearch" ? form : null),
    getElementById: (id) => ids[id],
    createElement: element,
  };
  const calls = [],
    jumps = [],
    copied = [],
    writes = [],
    history = [],
    feedback = [];
  function storage(area) {
    const record = (k, v) => {
      writes.push([area, k, v]);
    };
    return new Proxy(
      { setItem: record, getItem: () => null, removeItem() {} },
      {
        set(obj, k, v) {
          record(k, v);
          return true;
        },
      },
    );
  }
  const session = storage("session"),
    local = storage("local");
  const location = { search, pathname: "/", hash: "", assign: (path) => jumps.push(path) };
  const navigation = {
    replaceState: (_, title, path) => history.push(path),
    pushState: (_, title, path) => history.push(path),
  };
  const fetch = async (url, init) => {
    calls.push([url, init]);
    const key = url.includes("suggest.json")
      ? "agents"
      : url.includes("index.json")
        ? "servers"
        : url.includes("/agent?")
          ? "agent"
          : "check";
    const value = await data[key];
    if (value instanceof Error) throw value;
    if (value === 404) return { ok: false, status: 404 };
    return { ok: true, json: async () => (["agents", "servers"].includes(key) ? { [key]: value || [] } : value) };
  };
  let timer;
  if (data.legacy) {
    Object.assign(ids, { q: ids.hq, results: ids.hsug, qs: ids.hv });
    delete ids.hq;
    delete ids.hsug;
    delete ids.hv;
    form.classList = ids.results.classList = { add() {} };
    ids.q.form = form;
    doc.documentElement.getAttribute = () => doc.documentElement.lang;
    doc.querySelector = (s) => (s === ".qtry" ? ids.examples : null);
  }
  new Function(
    "document",
    "window",
    "fetch",
    "location",
    "setTimeout",
    "clearTimeout",
    "navigator",
    "sessionStorage",
    "localStorage",
    "history",
    data.legacy || inline,
  )(
    doc,
    {
      fetch,
      location,
      history: navigation,
      sessionStorage: session,
      localStorage: local,
      SF_fbNoMatch: (value) => feedback.push(value),
    },
    fetch,
    location,
    (fn) => (timer = fn),
    () => (timer = null),
    { clipboard: { writeText: async (text) => copied.push(text) } },
    session,
    local,
    navigation,
  );
  function type(v, submit = false) {
    const input = ids.hq || ids.q;
    input.value = v;
    input.emit("input");
    if (submit) form.emit("submit");
    else if (timer) timer();
    return tick();
  }
  return {
    ...ids,
    calls,
    jumps,
    type,
    copied,
    writes,
    history,
    feedback,
    location,
    followLanguageLink() {
      link.listeners.click?.({});
    },
    switchLang(l) {
      doc.documentElement.lang = l;
      doc.emit("click", { target: { closest: (s) => (s.includes("[data-set-lang]") ? toggle : null) } });
    },
  };
}
