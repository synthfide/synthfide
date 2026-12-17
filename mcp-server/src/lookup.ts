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

function parseUrl(s: string): URL | undefined {
  try { return new URL(s.includes("://") ? s : `https://${s}`); } catch { return undefined; }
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
      const l = s.toLowerCase();
      const m = l.includes("github.com")
        ? /github\.com[/:]([a-z0-9][a-z0-9-]*)\/([a-z0-9._-]+?)(?:\.git)?(?:[/#?].*)?$/.exec(l)
        : /^([a-z0-9][a-z0-9-]*)\/([a-z0-9._-]+)$/.exec(l);
      return m ? `gh:${m[1]}/${m[2]}` : undefined;
    }
    case "url": case "host": {
      const u = parseUrl(s), host = u?.hostname.toLowerCase() ?? "";
      if (!host || !host.includes(".")) return undefined;
      if (kind === "host") return "host:" + (host.startsWith("www.") ? host.slice(4) : host);
      return `url:${host}${u!.pathname.replace(/\/+$/, "")}`;
    }
  }
}

export function words(text: string): string[] {
  return (text.toLowerCase().match(/[a-z0-9]+/g) ?? []).filter((w) => w.length > 1 && !STOP.has(w));
}

export interface Target { keys: string[]; how: Record<string, string> }

/** Ordered candidate keys for free-form input: the most specific first. `how` says what each key was read as. */
export function parseTarget(input: string): Target {
  const s = input.trim().replace(/^["'`]+|["'`]+$/g, "");
  const keys: string[] = [], how: Record<string, string> = {};
  const add = (kind: Kind, raw: string | undefined, label: string) => { const k = norm(kind, raw); if (k && !how[k]) { keys.push(k); how[k] = label; } };
  const tok = s.split(/\s+/);
  const cmd = tok[0]?.toLowerCase();
  // install commands: the package is the first argument that is not an option
  const arg = (from: number) => tok.slice(from).find((t) => !t.startsWith("-") && !/^\$|^[A-Z_]+=/.test(t));
  if (cmd === "npx" || cmd === "bunx" || cmd === "pnpx" || (cmd === "pnpm" && tok[1] === "dlx") || (cmd === "npm" && (tok[1] === "exec" || tok[1] === "i" || tok[1] === "install"))) {
    add("npm", arg(cmd === "npx" || cmd === "bunx" || cmd === "pnpx" ? 1 : 2), "npm package");
  } else if (cmd === "uvx" || (cmd === "pipx" && tok[1] === "run") || (cmd === "pip" && tok[1] === "install") || (cmd === "uv" && tok[1] === "tool")) {
    add("pypi", arg(cmd === "uvx" ? 1 : cmd === "uv" ? 3 : 2), "PyPI package");
  } else if (cmd === "docker" || cmd === "podman") {
    // the image is the last word that looks like one (options may take values)
    const img = [...tok.slice(1)].reverse().find((t) => !t.startsWith("-") && /^[a-z0-9][a-z0-9._/:@-]*$/i.test(t) && (t.includes("/") || t.includes(":")));
    add("oci", img, "container image");
  } else if (tok.length === 1) {
    const first = s.split("/", 1)[0];
    if (/^https?:\/\//i.test(s)) {
      if (/github\.com/i.test(s)) add("gh", s, "GitHub repository");
      add("url", s, "remote URL"); add("host", s, "host");
    } else if (s.includes("/")) {
      add("name", s, "Registry name");
      if (/^@[^/]+\/[^/]+$/.test(s)) add("npm", s, "npm package");
      if (/^github\.com\//i.test(s)) add("gh", s, "GitHub repository");
      else if (!first.includes(".") && s.split("/").length === 2) add("gh", s, "GitHub repository");
      if (first.includes(".")) { add("oci", s, "container image"); add("url", s, "remote URL"); add("host", s, "host"); }
      else add("oci", s, "container image");
    } else {
      add("npm", s, "npm package"); add("pypi", s, "PyPI package");
      if (s.includes(".")) add("host", s, "host");
    }
  }
  return { keys, how };
}
