// Turns whatever an agent has (Registry name, npx/uvx/docker command, package name, GitHub URL, remote URL)
// into lookup keys. Same rules as mcp-score/lookup.py; both are tested against test/fixtures/lookup_vectors.json.
// 把智能体手里的任何标识（名称、安装命令、包名、仓库地址、远程地址）转换成查找键；规则与 lookup.py 相同，共用测试向量。

export const SHARDS = 1024;
/** Only space, tab, CR and LF are trimmed, as in lookup.py (String.trim() also removes U+FEFF and others; str.strip() does not). */
export const trimWs = (s: string) => s.replace(/^[ \t\r\n]+|[ \t\r\n]+$/g, "");
export const STOP = new Set(["mcp", "server", "servers", "the", "and", "for", "with", "to", "of", "a", "an", "your", "via", "model", "context",
  "protocol", "in", "on", "by", "from", "using", "use", "is", "it", "that", "this", "or", "as", "at", "be", "you"]);
export type Kind = "name" | "npm" | "pypi" | "oci" | "gh" | "url" | "host";
const enc = new TextEncoder();

/** FNV-1a 32-bit over the UTF-8 bytes; the low 10 bits as three hex digits. */
export function shard(key: string): string {
  let h = 0x811c9dc5;
  for (const b of enc.encode(key)) { h ^= b; h = Math.imul(h, 0x01000193) >>> 0; }
  return (h & (SHARDS - 1)).toString(16).padStart(3, "0");
}

const NPM_NAME = /^(?:@[a-z0-9~-][a-z0-9._~-]*\/)?[a-z0-9~][a-z0-9._~-]*$/; // npm's own rules for a package name
const NPM_VERSION = /^(?:@[a-z0-9._^~<>=*+-]*)?$/; // a version, range or tag; not a URL, path or git spec
const PYPI_NAME = /^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?$/; // PEP 508 project name
const OCI_NAME = /^[a-z0-9][a-z0-9._-]*(?::[0-9]+)?(?:\/[a-z0-9][a-z0-9._-]*)*$/; // registry host[:port] and path, after tag and digest are removed
const URL_RE = /^(?:([a-z][a-z0-9+.-]*):\/\/)?(?:[^@/?#\s]*@)?([a-z0-9.-]+)(?::([0-9]{1,5}))?(\/[^?#\s]*)?(?:[?#]\S*)?$/i;
const PATH_OK = /^[A-Za-z0-9\-._~/%!$&'()*+,;=:@]*$/;
const DOT_SEG = /\/(?:\.|%2e){1,2}(?:\/|$)/i; // /./ and /../ change which path a URL means: such URLs are not read

/** [scheme, host, port, path] for an ASCII http(s) URL, with or without the scheme. No URL library, so lookup.py gives the same answer. */
export function splitUrl(raw: string): [string, string, string, string] | undefined {
  const s = trimWs(raw);
  if (!/^[\x20-\x7e]*$/.test(s) || s.includes("\\")) return undefined; // printable ASCII only, as in lookup.py; // a backslash is a path separator to browsers: http://evil.test\@github.com is evil.test
  const m = URL_RE.exec(s);
  if (!m) return undefined;
  const scheme = (m[1] || "https").toLowerCase(), host = m[2].toLowerCase(), port = m[3] || "", path = m[4] || "";
  if ((scheme !== "http" && scheme !== "https") || !host.includes(".") || host.startsWith(".") || host.endsWith(".") || host.includes("..") || !PATH_OK.test(path) || DOT_SEG.test(path)) return undefined;
  return [scheme, host, port, path];
}

/** Canonical key for one kind of identifier, or undefined. */
export function norm(kind: Kind, raw: string | null | undefined): string | undefined {
  let s = trimWs(raw ?? "");
  if (!s) return undefined;
  switch (kind) {
    case "name": return "name:" + s.toLowerCase();
    case "npm": { // not \s: see lookup.py
      const m = /^(@[^/@ \t\r\n]+\/[^@ \t\r\n]+|[^@ \t\r\n/][^@ \t\r\n]*)(@.*)?$/s.exec(s.toLowerCase());
      if (m?.[2]?.startsWith("@npm:")) return norm("npm", m[2].slice(5)); // name@npm:real-package installs real-package
      return m && NPM_NAME.test(m[1]) && NPM_VERSION.test(m[2] ?? "") ? "npm:" + m[1] : undefined; // a URL, path or git spec (also after @) is not a registry package
    }
    case "pypi": {
      const name = s.split(/[=<>!~[ ;@]/, 1)[0], rest = s.slice(name.length);
      if (!PYPI_NAME.test(name) || rest.includes("@") || rest.includes("://")) return undefined; // name @ URL installs from that URL, not from PyPI
      return "pypi:" + name.replace(/[-_.]+/g, "-").toLowerCase();
    }
    case "oci": {
      s = s.toLowerCase().split("@", 1)[0];
      const last = s.slice(s.lastIndexOf("/") + 1);
      if (last.includes(":")) s = s.slice(0, s.length - last.length) + last.split(":", 1)[0];
      for (const p of ["docker.io/library/", "docker.io/", "index.docker.io/library/", "index.docker.io/"]) if (s.startsWith(p)) {
        const rest = s.slice(p.length), first = rest.split("/", 1)[0];
        if (!(rest.includes("/") && (first.includes(".") || first.includes(":") || first === "localhost"))) s = rest; // docker.io/ghcr.io/x is on Docker Hub, not ghcr.io
        break;
      }
      return OCI_NAME.test(s) ? "oci:" + s : undefined;
    }
    case "gh": {
      const low = s.toLowerCase();
      let m = /^(?:ssh:\/\/)?git@github\.com[:/]([a-z0-9][a-z0-9-]*)\/([a-z0-9._-]+?)(?:\.git)?\/?$/s.exec(low);
      if (!m) {
        const u = splitUrl(s);
        if (u && (u[1] === "github.com" || u[1] === "www.github.com") && !u[2]) // github.com:8443 is not GitHub
           m = /^\/([a-z0-9][a-z0-9-]*)\/([a-z0-9._-]+?)(?:\.git)?(?:\/.*)?$/s.exec(u[3].toLowerCase());
        else if (!u || !s.includes("://")) m = /^([a-z0-9][a-z0-9-]*)\/([a-z0-9._-]+)$/.exec(low);
      }
      return m ? `gh:${m[1]}/${m[2]}` : undefined;
    }
    case "url": case "host": {
      const u = splitUrl(s);
      if (!u) return undefined;
      const [scheme, host, port, path] = u;
      if (kind === "host") return "host:" + (host.startsWith("www.") ? host.slice(4) : host);
      const def = scheme === "https" ? "443" : "80";
      return `url:${scheme === "https" ? "" : scheme + "://"}${host}${port && port !== def ? ":" + port : ""}${path.replace(/\/+$/, "")}`;
    }
  }
}

export function words(text: string): string[] {
  return (text.toLowerCase().match(/[a-z0-9]+/g) ?? []).filter((w) => w.length > 1 && !STOP.has(w));
}

/** Keys in groups, most specific group first. Within a group, matches of different servers are ambiguous (e.g. a bare
 * word that is both an npm and a PyPI package); the first group with any match decides. `how` says what each key was read as. */
export interface Target { groups: string[][]; how: Record<string, string>; host: Set<string> }
// keys in `host` only ever give candidates to confirm: a shared host, or a command whose package could not be read for sure

// options that take a value, per command (a value never counts as the package or image)
const NPX_VAL = new Set(["-p", "--package", "-c", "--call", "--registry", "--cache", "--userconfig", "--prefix", "-w", "--workspace"]);
const UVX_VAL = new Set(["--from", "--with", "-w", "--python", "-p", "--index-url", "-i", "--extra-index-url", "--index", "--default-index", "--find-links", "-f", "--with-requirements", "--constraints", "-c", "--overrides", "--directory", "--project", "--cache-dir", "--config-file", "--env-file", "--python-preference"]);
const PIPX_VAL = new Set(["--spec", "--python", "--index-url", "-i", "--pip-args", "--suffix"]);
const DOCKER_VAL = new Set(["-e", "--env", "--env-file", "-v", "--volume", "-p", "--publish", "--name", "--network", "--net", "-w", "--workdir", "-u", "--user", "--entrypoint",
  "-m", "--memory", "--mount", "--platform", "-l", "--label", "--add-host", "--cpus", "--restart", "-h", "--hostname", "--pull", "--cap-add", "--cap-drop", "--device",
  "--dns", "--gpus", "--ipc", "--log-driver", "--log-opt", "--pid", "--runtime", "--security-opt", "--shm-size", "--tmpfs", "--ulimit", "--userns", "--expose", "--label-file", "--cidfile", "-a", "--attach",
  "--health-cmd", "--health-interval", "--health-timeout", "--health-retries", "--health-start-period", "--stop-signal", "--stop-timeout", "--memory-swap", "--memory-reservation",
  "--cpuset-cpus", "--cpu-shares", "-c", "--volumes-from", "--link", "--mac-address", "--ip", "--ip6", "--dns-search", "--dns-option", "--group-add", "--cgroupns", "--cgroup-parent",
  "--uts", "--isolation", "--network-alias", "--domainname", "--sysctl", "--annotation", "--blkio-weight", "--device-cgroup-rule", "--pids-limit", "--storage-opt"]);

// The options each command may carry for its package to be read exactly; any other option makes it a candidate.
const NPX_SURE = new Set(["-y", "--yes", "-q", "--quiet", "--package", "-p"]);
const UVX_SURE = new Set(["-q", "--quiet", "--from", "--python", "-p", "--offline", "--isolated", "--no-cache", "--refresh"]);
const PIPX_SURE = new Set(["--spec", "--python", "-q", "--quiet", "-v", "--verbose"]);
const DOCKER_SURE = new Set(["-i", "-t", "-it", "-ti", "-d", "--rm", "--init", "--interactive", "--tty", "--detach", "-e", "--env", "--env-file", "-v", "--volume",
  "-p", "--publish", "--name", "--network", "--net", "-w", "--workdir", "-u", "--user", "--pull", "--platform", "-m", "--memory", "--cpus", "--restart", "-l", "--label", "--add-host"]);

/** The first positional argument after `start`, skipping options and their values; `--opt=value` carries its own value.
 * `unsure` is set when an option not listed in `sure` came first: it may have taken the "positional" as its value, or changed what runs. */
function positional(tok: string[], start: number, withValue: Set<string>, sure: Set<string>): { value?: string; at: number; opts: Map<string, string>; unsure: boolean } {
  const opts = new Map<string, string>();
  let unsure = false;
  for (let i = start; i < tok.length; i++) {
    const t = tok[i];
    if (t === "--") return { value: tok[i + 1], at: tok.length, opts, unsure }; // nothing after -- is read as an option
    if (t.startsWith("-")) {
      const eq = t.indexOf("=");
      const name = eq > 0 ? t.slice(0, eq) : t;
      if (!sure.has(name)) unsure = true; // only the options listed for this command are read for sure (npm also accepts abbreviations such as --reg)
      if (eq > 0) opts.set(t.slice(0, eq), t.slice(eq + 1));
      else if (withValue.has(t)) { opts.set(t, tok[i + 1] ?? ""); i++; }
      continue;
    }
    if (/^[A-Za-z_][A-Za-z0-9_]*=(?!=)/.test(t)) continue; // KEY=value before the command
    return { value: t, at: i, opts, unsure };
  }
  return { at: tok.length, opts, unsure };
}

/** Removes secrets an agent might paste with a command or URL (env values, tokens, URL credentials and query strings).
 * Words are split as a shell splits them: on space, tab, CR and LF only (a no-break space is part of a word). */
const VAL = String.raw`(?:"[^"]*(?:"|$)|'[^']*(?:'|$)|\\[^]|[^ \t\n"'\\])+`; // a value: one shell word, quoted and plain pieces joined (a"b c"d); an unclosed quote runs to the end
const SP = String.raw`[ \t\n]`;
/** Only for what an answer repeats back: the target itself is read from the raw input, so nothing here changes which server is found. */
export function redact(input: string): string {
  return input
    .replace(new RegExp(String.raw`((?:^|${SP}|=|${SP}-e)(["'])[A-Za-z_][A-Za-z0-9_]*=)[^]*?(?:\2|$)(?:` + VAL + ")?", "g"), "$1…") // "NAME=value" quoted as a whole, and whatever is glued after it
    .replace(new RegExp(String.raw`((?:^|${SP})(?:-e|--env)(?:${SP}+|=)?[A-Za-z_][A-Za-z0-9_]*=)` + VAL, "g"), "$1…") // any value, even "==x" or -eNAME=x
    .replace(new RegExp(String.raw`((?:^|${SP})[A-Za-z_][A-Za-z0-9_]*=)(?!=)` + VAL, "g"), "$1…") // NAME=value, not pkg==1.0
    .replace(new RegExp(String.raw`((?:^|${SP})--?[a-z0-9_-]*(?:token|key|secret|password|auth)[a-z0-9_-]*(?:${SP}+|=))(?:(?:bearer|basic|token|digest)${SP}+)?` + VAL, "gi"), "$1…") // --api_key x, --auth Bearer x
    .replace(new RegExp(String.raw`((?:^|${SP})(?:-H|--header(?![A-Za-z0-9_-])))(?:${SP}+|=)?` + VAL, "g"), "$1 …") // a header value, glued (-H"x: y") or not
    .replace(new RegExp(String.raw`((?:authorization|[a-z-]*api[-_]?key|[a-z-]*token)[ \t]*:[ \t]*)(?:(?:bearer|basic|token|digest)[ \t]+)?` + VAL, "gi"), "$1…") // Authorization: Bearer x, X-Api-Key: x
    .replace(new RegExp(String.raw`\b(bearer${SP}+)` + VAL, "gi"), "$1…")
    .replace(/((?:\w+:)?\/\/)[^@/?# \t\n]*@/g, "$1") // sign-in before the host only: an @ in the query is not a sign-in, and the host stays
    .replace(/(^|[ \t\n"'])[^ \t\n@/:"']+:[^ \t\n@/]*@/g, "$1") // user:pass@ without https://, before any host (localhost, 127.0.0.1:8080, a name)
    .replace(/[?#][^ \t\n]*/g, "") // no query or fragment is repeated, with or without https://
    .replace(/((?:^|[ \t\n"'])[a-z][a-z0-9+.-]*:\/\/(?!(?:www\.)?(?:github|gitlab)\.com\/)[^/ \t\n"']+)\/[^ \t\n]+/gi, "$1/…") // after https://host, any path (quotes and all)
    // an address's path is not repeated past what names a server: a host with https://, a port, localhost or an IP keeps
    // only host and port (GitHub and GitLab keep owner/repo); any other a/b/c keeps a/b, the shape of a Registry name
    .replace(/(^|[ \t\n"'])((?:[a-z][a-z0-9+.-]*:\/\/)?)((?:www\.)?(?:github|gitlab)\.com\/[^ \t\n/"']+\/[^ \t\n/"']+|[^ \t\n/"']+)(\/[^ \t\n"']*)?/gi,
      (m, pre: string, scheme: string, head: string, path?: string) => {
        if (!path || path === "/") return m;
        const hosty = !!scheme || /:[0-9]+$/.test(head) || /^(localhost|[0-9]+(\.[0-9]+){3})(:|$)/i.test(head);
        if (/^(?:www\.)?(?:github|gitlab)\.com\//i.test(head)) return pre + scheme + head + (path.length > 1 ? "/…" : "");
        if (hosty) return pre + scheme + head + "/…";
        const seg = path.split("/"); // ["", "b", "c", ...]
        return seg.length > 2 ? pre + head + "/" + seg[1] + "/…" : m;
      })
    .slice(0, 300);
}

/** What an answer says it looked up. A pasted command is never echoed: only the package, image or URL read from it. */
export function echoOf(raw: string, t: Target): string {
  if (!/[ \t\n]/.test(raw)) {
    const s = raw.replace(/^["'`]+|["'`]+$/g, "");
    // a link (with a scheme, starting with //, or with a sign-in) is rebuilt from its parts: scheme, host and port, plus
    // owner/repo on GitHub and GitLab; nothing else of it is repeated, whatever characters its path holds
    if (/^[a-z][a-z0-9+.-]*:\/\//i.test(s) || s.startsWith("//") || /^[^/@]*:[^/]*@/.test(s)) {
      const u = splitUrl(s.startsWith("//") ? "https:" + s : s);
      if (!u) return "…";
      const [scheme, host, port, path] = u, base = `${s.startsWith("//") ? "" : scheme + ":"}//${host}${port ? ":" + port : ""}`;
      const gh = /^(?:www\.)?(?:github|gitlab)\.com$/.test(host) && /^\/[A-Za-z0-9._-]+\/[A-Za-z0-9._-]+/.exec(path)?.[0];
      return base + (gh ? gh + (path.length > gh.length && path !== gh + "/" ? "/…" : "") : path && path !== "/" ? "/…" : path);
    }
    return redact(raw);
  }
  const parts = raw.split(/[ \t\n]+/);
  const launcher = /^(?:npx|bunx|pnpx|pnpm|npm|uvx|uv|pipx|docker|podman)$/i.test(parts[0]);
  if (!launcher && parts.every((w) => /^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(w))) return redact(parts.join(" ")); // plain words: a search (Bearer x is still a key)
  const exact = t.groups[0]?.filter((k) => !t.host.has(k));
  if (exact?.length) return exact.map((k) => k.slice(k.indexOf(":") + 1)).join(" / "); // validated names read for sure from a plain command
  const cmd = /^[A-Za-z0-9._-]+$/.test(parts[0]) ? parts[0] + " " : "";
  return `${cmd}…`; // anything else from a command may be a secret: nothing is echoed
}

export function parseTarget(input: string): Target {
  const s = trimWs(input).replace(/^["'`]+|["'`]+$/g, "");
  const groups: string[][] = [], how: Record<string, string> = {}, host = new Set<string>();
  const group = (items: [Kind, string | undefined, string][], unsure = false) => {
    const g: string[] = [];
    for (const [kind, raw, label] of items) { const k = norm(kind, raw); if (k && !how[k]) { g.push(k); how[k] = label; if (kind === "host" || unsure) host.add(k); } }
    if (g.length) groups.push(g);
  };
  // shell-like words: quotes keep spaces inside one word (-e TOKEN="a b"), then the quotes are dropped
  // a backslash escapes the next character (a\ b is one word), and makes the command uncertain: its parts are then only candidates
  const tok = (s.match(/(?:\\[^]|[^ \t\n"'\\]+|"[^"]*"|'[^']*')+/g) ?? []).map((t) => t.replace(/\\([^])|"([^"]*)"|'([^']*)'/g, "$1$2$3")), cmd = tok[0]?.toLowerCase() ?? "";
  // Only a plain command is read exactly. An escape, a line break (several commands), a control or non-ASCII character, or any shell syntax ($( ), `, ;, |, &, <, >,
  // globs and brackets, braces, comments) can change what actually runs, so whatever is read from such a command is only a candidate.
  const plain = !s.includes("\\") && !/[^\x20-\x7e\t]/.test(s) && !/[$`;|&<>(){}*?!\[\]#]/.test(s);
  // With --package, --from or --spec the word that runs is a program name, which any package on PATH may provide
  // (npx --package=@playwright/mcp -- mcp may start another server): such a command is only a candidate.
  // npm and uv also read options written after the package name (npm exec fetch --package=other): those make it a candidate
  const optionAfter = (at: number) => { const end = tok.indexOf("--", at); return tok.slice(at + 1, end < 0 ? tok.length : end).some((t) => t.startsWith("-")); };
  if (["npx", "bunx", "pnpx"].includes(cmd) || (cmd === "pnpm" && tok[1] === "dlx") || (cmd === "npm" && ["exec", "x"].includes(tok[1]))) {
    const { value, at, opts, unsure } = positional(tok, ["npx", "bunx", "pnpx"].includes(cmd) ? 1 : 2, NPX_VAL, NPX_SURE);
    const pkg = opts.get("--package") ?? opts.get("-p");
    group([["npm", pkg ?? value, "npm package"]], unsure || !plain || optionAfter(at) || pkg !== undefined);
  } else if (cmd === "uvx" || (cmd === "uv" && tok[1] === "tool" && tok[2] === "run")) {
    const { value, at, opts, unsure } = positional(tok, cmd === "uvx" ? 1 : 3, UVX_VAL, UVX_SURE);
    const from = opts.get("--from");
    group([["pypi", from ?? value, "PyPI package"]], unsure || !plain || optionAfter(at) || from !== undefined);
  } else if (cmd === "pipx" && tok[1] === "run") {
    const { value, at, opts, unsure } = positional(tok, 2, PIPX_VAL, PIPX_SURE);
    const spec = opts.get("--spec");
    group([["pypi", spec ?? value, "PyPI package"]], unsure || !plain || optionAfter(at) || spec !== undefined);
  } else if ((cmd === "docker" || cmd === "podman") && (tok[1] === "run" || (tok[1] === "container" && tok[2] === "run"))) {
    const { value, unsure } = positional(tok, tok[1] === "run" ? 2 : 3, DOCKER_VAL, DOCKER_SURE);
    group([["oci", value, "container image"]], unsure || !plain); // what follows the image is the container's own arguments
  } else if (tok.length === 1) {
    const first = s.split("/", 1)[0];
    if (/^[a-z][a-z0-9+.-]*:\/\//i.test(s) || /^git@/i.test(s)) {
      group([["gh", s, "GitHub repository"]]);
      group([["url", s, "remote URL"]]);
      group([["host", s, "host"]]);
    } else if (s.includes("/")) {
      group([["name", s, "Registry name"]]);
      if (/^@[^/]+\/[^/]+$/.test(s)) group([["npm", s, "npm package"]]);
      else if (!first.includes(".") && s.split("/").length === 2) group([["gh", s, "GitHub repository"], ["oci", s, "container image"]]);
      else if (first.includes(".")) { group([["oci", s, "container image"], ["url", s, "remote URL"]]); group([["host", s, "host"]]); }
    } else {
      group([["npm", s, "npm package"], ["pypi", s, "PyPI package"], ["oci", s, "container image"]]);
      if (s.includes(".")) group([["host", s, "host"]]);
    }
  }
  return { groups, how, host };
}
