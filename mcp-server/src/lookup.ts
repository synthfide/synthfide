// Turns whatever an agent has (Registry name, npx/uvx/docker command, package name, GitHub URL, remote URL)
// into lookup keys. Same rules as mcp-score/lookup.py; both are tested against test/fixtures/lookup_vectors.json.
// 把智能体手里的任何标识（名称、安装命令、包名、仓库地址、远程地址）转换成查找键；规则与 lookup.py 相同，共用测试向量。

export const SHARDS = 1024;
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

const URL_RE = /^(?:([a-z][a-z0-9+.-]*):\/\/)?(?:[^@/?#\s]*@)?([a-z0-9.-]+)(?::([0-9]{1,5}))?(\/[^?#\s]*)?(?:[?#]\S*)?$/i;
const PATH_OK = /^[A-Za-z0-9\-._~/%!$&'()*+,;=:@]*$/;

/** [scheme, host, port, path] for an ASCII http(s) URL, with or without the scheme. No URL library, so lookup.py gives the same answer. */
export function splitUrl(raw: string): [string, string, string, string] | undefined {
  const s = raw.trim();
  if (!/^[\x00-\x7f]*$/.test(s)) return undefined;
  const m = URL_RE.exec(s);
  if (!m) return undefined;
  const scheme = (m[1] || "https").toLowerCase(), host = m[2].toLowerCase(), port = m[3] || "", path = m[4] || "";
  if ((scheme !== "http" && scheme !== "https") || !host.includes(".") || host.startsWith(".") || host.endsWith(".") || host.includes("..") || !PATH_OK.test(path)) return undefined;
  return [scheme, host, port, path];
}

/** Canonical key for one kind of identifier, or undefined. */
export function norm(kind: Kind, raw: string | null | undefined): string | undefined {
  let s = (raw ?? "").trim();
  if (!s) return undefined;
  switch (kind) {
    case "name": return "name:" + s.toLowerCase();
    case "npm": { const m = /^(@[^/@\s]+\/[^@\s]+|[^@\s/][^@\s]*)(@.*)?$/.exec(s.toLowerCase()); return m ? "npm:" + m[1] : undefined; }
    case "pypi": { s = s.split(/[=<>!~[ ]/, 1)[0]; return s ? "pypi:" + s.replace(/[-_.]+/g, "-").toLowerCase() : undefined; }
    case "oci": {
      s = s.toLowerCase().split("@", 1)[0];
      const last = s.slice(s.lastIndexOf("/") + 1);
      if (last.includes(":")) s = s.slice(0, s.length - last.length) + last.split(":", 1)[0];
      for (const p of ["docker.io/library/", "docker.io/", "index.docker.io/library/", "index.docker.io/"]) if (s.startsWith(p)) { s = s.slice(p.length); break; }
      return s ? "oci:" + s : undefined;
    }
    case "gh": {
      const low = s.toLowerCase();
      let m = /^(?:ssh:\/\/)?git@github\.com[:/]([a-z0-9][a-z0-9-]*)\/([a-z0-9._-]+?)(?:\.git)?\/?$/.exec(low);
      if (!m) {
        const u = splitUrl(s);
        if (u && (u[1] === "github.com" || u[1] === "www.github.com")) m = /^\/([a-z0-9][a-z0-9-]*)\/([a-z0-9._-]+?)(?:\.git)?(?:\/.*)?$/.exec(u[3].toLowerCase());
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
      return `url:${host}${port && port !== def ? ":" + port : ""}${path.replace(/\/+$/, "")}`;
    }
  }
}

export function words(text: string): string[] {
  return (text.toLowerCase().match(/[a-z0-9]+/g) ?? []).filter((w) => w.length > 1 && !STOP.has(w));
}

/** Keys in groups, most specific group first. Within a group, matches of different servers are ambiguous (e.g. a bare
 * word that is both an npm and a PyPI package); the first group with any match decides. `how` says what each key was read as. */
export interface Target { groups: string[][]; how: Record<string, string>; host: Set<string> }

// options that take a value, per command (a value never counts as the package or image)
const NPX_VAL = new Set(["-p", "--package", "-c", "--call", "--registry", "--cache", "--userconfig", "--prefix", "-w", "--workspace"]);
const UVX_VAL = new Set(["--from", "--with", "-w", "--python", "-p", "--index-url", "-i", "--extra-index-url", "--index", "--default-index", "--find-links", "-f", "--with-requirements", "--constraints", "-c", "--overrides", "--directory", "--project", "--cache-dir", "--config-file", "--env-file", "--python-preference"]);
const PIPX_VAL = new Set(["--spec", "--python", "--index-url", "-i", "--pip-args", "--suffix"]);
const DOCKER_VAL = new Set(["-e", "--env", "--env-file", "-v", "--volume", "-p", "--publish", "--name", "--network", "--net", "-w", "--workdir", "-u", "--user", "--entrypoint",
  "-m", "--memory", "--mount", "--platform", "-l", "--label", "--add-host", "--cpus", "--restart", "-h", "--hostname", "--pull", "--cap-add", "--cap-drop", "--device",
  "--dns", "--gpus", "--ipc", "--log-driver", "--log-opt", "--pid", "--runtime", "--security-opt", "--shm-size", "--tmpfs", "--ulimit", "--userns", "--expose", "--label-file", "--cidfile", "-a", "--attach"]);

/** The first positional argument after `start`, skipping options and their values; `--opt=value` carries its own value. */
function positional(tok: string[], start: number, withValue: Set<string>): { value?: string; opts: Map<string, string> } {
  const opts = new Map<string, string>();
  for (let i = start; i < tok.length; i++) {
    const t = tok[i];
    if (t === "--") return { value: tok[i + 1], opts };
    if (t.startsWith("-")) {
      const eq = t.indexOf("=");
      if (eq > 0) opts.set(t.slice(0, eq), t.slice(eq + 1));
      else if (withValue.has(t)) { opts.set(t, tok[i + 1] ?? ""); i++; }
      continue;
    }
    if (/^[A-Za-z_][A-Za-z0-9_]*=(?!=)/.test(t)) continue; // KEY=value before the command
    return { value: t, opts };
  }
  return { opts };
}

/** Removes secrets an agent might paste with a command or URL (env values, tokens, URL credentials and query strings). */
const VAL = String.raw`(?:"[^"]*"|'[^']*'|\S+)`; // a value: quoted (spaces allowed) or one word
export function redact(input: string): string {
  return input
    .replace(new RegExp(String.raw`((?:^|\s)(?:-e|--env)(?:\s+|=)[A-Za-z_][A-Za-z0-9_]*=)` + VAL, "g"), "$1…") // any value, even "==x"
    .replace(new RegExp(String.raw`((?:^|\s)[A-Za-z_][A-Za-z0-9_]*=)(?!=)` + VAL, "g"), "$1…") // NAME=value, not pkg==1.0
    .replace(new RegExp(String.raw`((?:^|\s)--?[a-z-]*(?:token|key|secret|password|auth)[a-z-]*(?:\s+|=))` + VAL, "gi"), "$1…")
    .replace(/(\w+:\/\/)[^@/\s]*@/g, "$1")
    .replace(/(\w+:\/\/[^\s?#]*)[?#]\S*/g, "$1")
    .slice(0, 300);
}

export function parseTarget(input: string): Target {
  const s = input.trim().replace(/^["'`]+|["'`]+$/g, "");
  const groups: string[][] = [], how: Record<string, string> = {}, host = new Set<string>();
  const group = (items: [Kind, string | undefined, string][]) => {
    const g: string[] = [];
    for (const [kind, raw, label] of items) { const k = norm(kind, raw); if (k && !how[k]) { g.push(k); how[k] = label; if (kind === "host") host.add(k); } }
    if (g.length) groups.push(g);
  };
  // shell-like words: quotes keep spaces inside one word (-e TOKEN="a b"), then the quotes are dropped
  const tok = (s.match(/(?:[^\s"']+|"[^"]*"|'[^']*')+/g) ?? []).map((t) => t.replace(/"([^"]*)"|'([^']*)'/g, "$1$2")), cmd = tok[0]?.toLowerCase() ?? "";
  if (["npx", "bunx", "pnpx"].includes(cmd) || (cmd === "pnpm" && tok[1] === "dlx") || (cmd === "npm" && ["exec", "x"].includes(tok[1]))) {
    const { value, opts } = positional(tok, ["npx", "bunx", "pnpx"].includes(cmd) ? 1 : 2, NPX_VAL);
    group([["npm", opts.get("--package") ?? opts.get("-p") ?? value, "npm package"]]);
  } else if (cmd === "uvx" || (cmd === "uv" && tok[1] === "tool" && tok[2] === "run")) {
    const { value, opts } = positional(tok, cmd === "uvx" ? 1 : 3, UVX_VAL);
    group([["pypi", opts.get("--from") ?? value, "PyPI package"]]);
  } else if (cmd === "pipx" && tok[1] === "run") {
    const { value, opts } = positional(tok, 2, PIPX_VAL);
    group([["pypi", opts.get("--spec") ?? value, "PyPI package"]]);
  } else if ((cmd === "docker" || cmd === "podman") && (tok[1] === "run" || (tok[1] === "container" && tok[2] === "run"))) {
    group([["oci", positional(tok, tok[1] === "run" ? 2 : 3, DOCKER_VAL).value, "container image"]]);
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
