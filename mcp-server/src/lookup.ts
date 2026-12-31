// Turns whatever an agent has (Registry name, npx/uvx/docker command, package name, GitHub URL, remote URL)
// into lookup keys. Same rules as mcp-score/lookup.py; both are tested against test/fixtures/lookup_vectors.json.
// 把智能体手里的任何标识（名称、安装命令、包名、仓库地址、远程地址）转换成查找键；规则与 lookup.py 相同，共用测试向量。

import { trimWs, splitUrl, norm, NPM_ALIAS } from "./normalize.js";
export { trimWs, splitUrl, norm };
export const SHARDS = 1024;
export const STOP = new Set([
  "mcp",
  "server",
  "servers",
  "the",
  "and",
  "for",
  "with",
  "to",
  "of",
  "a",
  "an",
  "your",
  "via",
  "model",
  "context",
  "protocol",
  "in",
  "on",
  "by",
  "from",
  "using",
  "use",
  "is",
  "it",
  "that",
  "this",
  "or",
  "as",
  "at",
  "be",
  "you",
]);
export type Kind = "name" | "npm" | "pypi" | "oci" | "gh" | "url" | "host";
const enc = new TextEncoder();

/** FNV-1a 32-bit over the UTF-8 bytes; the low 10 bits as three hex digits. */
export function shard(key: string): string {
  let h = 0x811c9dc5;
  for (const b of enc.encode(key)) {
    h ^= b;
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return (h & (SHARDS - 1)).toString(16).padStart(3, "0");
}

export function words(text: string): string[] {
  return (text.toLowerCase().match(/[a-z0-9]+/g) ?? []).filter((w) => w.length > 1 && !STOP.has(w));
}

/** Keys in groups, most specific group first. Within a group, matches of different servers are ambiguous (e.g. a bare
 * word that is both an npm and a PyPI package); the first group with any match decides. `how` says what each key was read as. */
export interface Target {
  groups: string[][];
  how: Record<string, string>;
  host: Set<string>;
  npmAlias?: boolean;
  targetLimit?: number;
}
// keys in `host` only ever give candidates to confirm: a shared host, or a command whose package could not be read for sure

// options that take a value, per command (a value never counts as the package or image)
const NPX_VAL = new Set([
  "-p",
  "--package",
  "-c",
  "--call",
  "--registry",
  "--cache",
  "--userconfig",
  "--prefix",
  "-w",
  "--workspace",
]);
const UVX_VAL = new Set([
  "--from",
  "--with",
  "-w",
  "--python",
  "-p",
  "--index-url",
  "-i",
  "--extra-index-url",
  "--index",
  "--default-index",
  "--find-links",
  "-f",
  "--with-requirements",
  "--constraints",
  "-c",
  "--overrides",
  "--directory",
  "--project",
  "--cache-dir",
  "--config-file",
  "--env-file",
  "--python-preference",
]);
const PIPX_VAL = new Set(["--spec", "--python", "--index-url", "-i", "--pip-args", "--suffix"]);
const DOCKER_VAL = new Set([
  "-e",
  "--env",
  "--env-file",
  "-v",
  "--volume",
  "-p",
  "--publish",
  "--name",
  "--network",
  "--net",
  "-w",
  "--workdir",
  "-u",
  "--user",
  "--entrypoint",
  "-m",
  "--memory",
  "--mount",
  "--platform",
  "-l",
  "--label",
  "--add-host",
  "--cpus",
  "--restart",
  "-h",
  "--hostname",
  "--pull",
  "--cap-add",
  "--cap-drop",
  "--device",
  "--dns",
  "--gpus",
  "--ipc",
  "--log-driver",
  "--log-opt",
  "--pid",
  "--runtime",
  "--security-opt",
  "--shm-size",
  "--tmpfs",
  "--ulimit",
  "--userns",
  "--expose",
  "--label-file",
  "--cidfile",
  "-a",
  "--attach",
  "--health-cmd",
  "--health-interval",
  "--health-timeout",
  "--health-retries",
  "--health-start-period",
  "--stop-signal",
  "--stop-timeout",
  "--memory-swap",
  "--memory-reservation",
  "--cpuset-cpus",
  "--cpu-shares",
  "-c",
  "--volumes-from",
  "--link",
  "--mac-address",
  "--ip",
  "--ip6",
  "--dns-search",
  "--dns-option",
  "--group-add",
  "--cgroupns",
  "--cgroup-parent",
  "--uts",
  "--isolation",
  "--network-alias",
  "--domainname",
  "--sysctl",
  "--annotation",
  "--blkio-weight",
  "--device-cgroup-rule",
  "--pids-limit",
  "--storage-opt",
]);

// The options each command may carry for its package to be read exactly; any other option makes it a candidate.
const NPX_SURE = new Set(["-y", "--yes", "-q", "--quiet", "--package", "-p"]);
const UVX_SURE = new Set([
  "-q",
  "--quiet",
  "--from",
  "--python",
  "-p",
  "--offline",
  "--isolated",
  "--no-cache",
  "--refresh",
]);
const PIPX_SURE = new Set(["--spec", "--python", "-q", "--quiet", "-v", "--verbose"]);
const DOCKER_SURE = new Set([
  "-i",
  "-t",
  "-it",
  "-ti",
  "-d",
  "--rm",
  "--init",
  "--interactive",
  "--tty",
  "--detach",
  "-e",
  "--env",
  "--env-file",
  "-v",
  "--volume",
  "-p",
  "--publish",
  "--name",
  "--network",
  "--net",
  "-w",
  "--workdir",
  "-u",
  "--user",
  "--pull",
  "--platform",
  "-m",
  "--memory",
  "--cpus",
  "--restart",
  "-l",
  "--label",
  "--add-host",
]);

/** The first positional argument after `start`, skipping options and their values; `--opt=value` carries its own value.
 * `unsure` is set when an option not listed in `sure` came first: it may have taken the "positional" as its value, or changed what runs. */
function positional(
  tok: string[],
  start: number,
  withValue: Set<string>,
  sure: Set<string>,
): { value?: string; at: number; opts: Map<string, string>; unsure: boolean } {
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
      else if (withValue.has(t)) {
        opts.set(t, tok[i + 1] ?? "");
        i++;
      }
      continue;
    }
    if (/^[A-Za-z_][A-Za-z0-9_]*=(?!=)/.test(t)) continue; // KEY=value before the command
    return { value: t, at: i, opts, unsure };
  }
  return { at: tok.length, opts, unsure };
}

/** Removes secrets an agent might paste with a command or URL (env values, tokens, URL credentials and query strings).
 * Words are split as a shell splits them: on space, tab, CR and LF only (a no-break space is part of a word). */
const VAL = String.raw`(?:"[^"]*"|'[^']*'|(?:\\[^]|[^ \t\n])+)`; // a value: quoted (spaces allowed) or one shell word
const SP = String.raw`[ \t\n]`;
export function redact(input: string): string {
  return input
    .replace(new RegExp(String.raw`((?:^|${SP}|=|${SP}-e)"[A-Za-z_][A-Za-z0-9_]*=)[^"]*`, "g"), "$1…")
    .replace(new RegExp(String.raw`((?:^|${SP}|=|${SP}-e)'[A-Za-z_][A-Za-z0-9_]*=)[^']*`, "g"), "$1…") // "NAME=value" quoted as a whole
    .replace(new RegExp(String.raw`((?:^|${SP})(?:-e|--env)(?:${SP}+|=)?[A-Za-z_][A-Za-z0-9_]*=)` + VAL, "g"), "$1…") // any value, even "==x" or -eNAME=x
    .replace(new RegExp(String.raw`((?:^|${SP})[A-Za-z_][A-Za-z0-9_]*=)(?!=)` + VAL, "g"), "$1…") // NAME=value, not pkg==1.0
    .replace(
      new RegExp(
        String.raw`((?:^|${SP})--?[a-z0-9_-]*(?:token|key|secret|password|auth)[a-z0-9_-]*(?:${SP}+|=))` + VAL,
        "gi",
      ),
      "$1…",
    )
    .replace(/(\w+:\/\/)[^@/?# \t\n]*@/g, "$1") // sign-in before the host only: an @ in a query is not one
    .replace(/(\w+:\/\/[^ \t\n?#]*)[?#][^ \t\n]*/g, "$1")
    .slice(0, 300);
}

/** What an answer says it looked up. A pasted command is never echoed: only the package, image or URL read from it. */
export function echoOf(raw: string, t: Target): string {
  if (!/[ \t\n]/.test(raw)) return echoWord(raw);
  const parts = raw.split(/[ \t\n]+/);
  const launcher = /^(?:npx|bunx|pnpx|pnpm|npm|yarn|uvx|uv|pipx|pip3?|docker|podman)$/i.test(parts[0]);
  if (!launcher && parts.every((w) => /^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(w)))
    // plain words: a search; the word after "bearer" is a key
    return parts.map((w, i) => (i > 0 && /^bearer$/i.test(parts[i - 1]) ? "…" : w)).join(" ");
  const exact = t.groups[0]?.filter((k) => !t.host.has(k));
  if (exact?.length) return exact.map((k) => k.slice(k.indexOf(":") + 1)).join(" / "); // validated names read for sure from a plain command
  const cmd = /^[A-Za-z0-9._-]+$/.test(parts[0]) ? parts[0] + " " : "";
  return `${cmd}…`; // anything else from a command may be a secret: nothing is echoed
}

/** One pasted word, repeated back only in shapes that name a server; anything else is "…". Nothing of the input is
 * passed through as it is unless every character is one a name, package or Registry name uses. */
function echoWord(raw: string): string {
  const s = raw.replace(/^["'`]+|["'`]+$/g, "");
  const SAFE = "[A-Za-z0-9@][A-Za-z0-9._@-]*";
  const local = /^(localhost|[0-9]{1,3}(?:\.[0-9]{1,3}){3})(:[0-9]+)?(\/|$)/i.exec(s); // a local or numeric address: host and port only
  if (local) return local[1] + (local[2] ?? "") + (s.length > local[0].length ? "/…" : (local[3] ?? ""));
  if (new RegExp(`^${SAFE}(?:/${SAFE})?$`).test(s)) return s; // a name, a package, a Registry name (one slash)
  if (new RegExp(`^${SAFE}(?:/${SAFE}){2,}$`).test(s)) return s.split("/").slice(0, 2).join("/") + "/…"; // more than a Registry name: the rest is not repeated
  if (/^[A-Za-z0-9][A-Za-z0-9._-]*(?:===?|[<>!~]=?)[A-Za-z0-9.*+!_-]+$/.test(s)) return s; // a Python requirement: pkg==1.0
  if (/^git@github\.com:[A-Za-z0-9-]+\/[A-Za-z0-9._-]+$/.test(s)) return s;
  // a link: rebuilt from its parts (scheme, host, port), owner/repo kept only on github.com or gitlab.com without a port
  if (/^(?:[a-z][a-z0-9+.-]*:)?\/\//i.test(s) || /^[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?::[0-9]+)?(?:\/|$)/.test(s)) {
    const u = splitUrl(s.startsWith("//") ? "https:" + s : s);
    if (!u) return "…";
    const [scheme, host, port, path] = u;
    const base =
      (/^[a-z][a-z0-9+.-]*:\/\//i.test(s) ? scheme + "://" : s.startsWith("//") ? "//" : "") +
      host +
      (port ? ":" + port : "");
    const repo =
      !port && /^(?:www\.)?(?:github|gitlab)\.com$/.test(host)
        ? /^\/[A-Za-z0-9._-]+\/[A-Za-z0-9._-]+(?=\/|$)/.exec(path)?.[0]
        : undefined;
    if (repo) return base + repo + (path.length > repo.length + 1 ? "/…" : "");
    return base + (path && path !== "/" ? "/…" : path);
  }
  return "…";
}

// Keep adjacent quoted and unquoted fragments in one argument, including --option="value".
function shellWords(line: string) {
  const words = [];
  let word = "",
    quote = "",
    started = false;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (!quote && /[ \t\n]/.test(c)) {
      if (started) words.push(word);
      word = "";
      started = false;
      continue;
    }
    started = true;
    if (c === "\\" && quote !== "'") {
      if (++i === line.length) return { words: [...words, word], complete: false };
      if (quote === '"' && !/["\\$\x60\n]/.test(line[i])) word += "\\";
      word += line[i];
    } else if (c === quote) quote = "";
    else if (!quote && (c === '"' || c === "'")) quote = c;
    else word += c;
  }
  if (started) words.push(word);
  return { words, complete: !quote };
}

// Even a cold lookup fits the Worker's 45 reads: 8 package shards, up to 8 word shards and 5 candidate details.
const MAX_INSTALL_TARGETS = 8;
const GLOBAL = ["-g", "--global"];
const PNPM_ROOT = ["-w", "--workspace-root"];
const INSTALL_OPTIONS = {
  npm: {
    flags: new Set([
      ...GLOBAL,
      "-D",
      "--save-dev",
      "--dev",
      "-S",
      "--save",
      "-E",
      "--save-exact",
      "--exact",
      "--workspaces",
    ]),
    values: new Set([
      "--registry",
      "--reg",
      "--tag",
      "--scope",
      "--prefix",
      "-C",
      "--cache",
      "--userconfig",
      "--globalconfig",
      "--workspace",
      "-w",
      "--omit",
      "--include",
      "--only",
      "--also",
      "--install-strategy",
      "--save-prefix",
      "--before",
      "--enjoy-by",
      "--lockfile-version",
      "--location",
      "-L",
      "--audit-level",
      "--access",
      "--loglevel",
      "--logs-dir",
      "--logs-max",
      "--heading",
      "--user-agent",
      "--os",
      "--cpu",
      "--libc",
      "--script-shell",
      "--node-options",
      "--node-gyp",
      "--git",
      "--umask",
      "--depth",
      "--package",
      "--call",
      "-c",
      "--allow-git",
      "--allow-directory",
      "--allow-file",
      "--allow-remote",
      "--allow-scripts",
      "--min-release-age",
      "--min-release-age-exclude",
      "--proxy",
      "--https-proxy",
      "--noproxy",
      "--local-address",
      "--ca",
      "--cafile",
      "--cert",
      "--key",
      "--auth-type",
      "--otp",
      "--replace-registry-host",
      "--maxsockets",
      "--fetch-timeout",
      "--fetch-retries",
      "--fetch-retry-factor",
      "--fetch-retry-mintimeout",
      "--fetch-retry-maxtimeout",
    ]),
  },
  pnpm: {
    flags: new Set([...GLOBAL, ...PNPM_ROOT, "--workspace", "-D", "--save-dev", "-E", "--save-exact"]),
    values: new Set(["--registry", "--cache", "--userconfig", "--prefix", "--filter", "-C", "--dir"]),
  },
  yarn: {
    flags: new Set(["-D", "--dev", "-E", "--exact", "-W", "--ignore-workspace-root-check"]),
    values: new Set(["--registry", "--cache-folder", "--cwd", "--prefix"]),
  },
  pip: {
    flags: new Set(["-U", "--upgrade", "--user", "--no-deps", "-q", "--quiet", "-v", "--verbose"]),
    values: new Set([
      "-i",
      "--index-url",
      "--extra-index-url",
      "-f",
      "--find-links",
      "-r",
      "--requirement",
      "-c",
      "--constraint",
      "-t",
      "--target",
      "--prefix",
      "--root",
      "--proxy",
      "--trusted-host",
      "--cache-dir",
    ]),
  },
};

// Installers can take several packages, with flags before or after them. Count all
// operands before normalization so even an unrecognized second target prevents an exact match.
function installArgs(cmd: string, tok: string[]) {
  if (cmd === "pip3") cmd = "pip";
  if (cmd !== "npm" && cmd !== "pnpm" && cmd !== "yarn" && cmd !== "pip") return;
  const { flags, values } = INSTALL_OPTIONS[cmd];
  const pip = cmd === "pip";
  let i = 1;
  if (cmd === "npm" || cmd === "pnpm") {
    while (GLOBAL.includes(tok[i]) || (cmd === "pnpm" && PNPM_ROOT.includes(tok[i]))) i++;
  }
  if (cmd === "yarn" && tok[i] === "global") i++;
  const action = tok[i++];
  if (cmd === "npm" ? !["install", "i", "add"].includes(action) : action !== (pip ? "install" : "add")) return;

  const packages: string[] = [];
  let options = true,
    unsure = false;
  for (; i < tok.length; i++) {
    const t = tok[i];
    if (options && t === "--") {
      options = false;
      continue;
    }
    if (options && t.startsWith("-")) {
      if (flags.has(t)) continue;
      unsure = true;
      if (values.has(t)) i++;
      continue;
    }
    // PyPI normalization accepts a name prefix even when the remainder is not a requirement.
    if (pip && !/^[\w.-]+(?:(?:===?|~=)[\w.+-]+)?$/.test(t)) unsure = true;
    packages.push(t);
  }
  return { pip, packages, unsure: unsure || packages.length !== 1 };
}

export function parseTarget(input: string): Target {
  const s = trimWs(input).replace(/^["'`]+|["'`]+$/g, "");
  const groups: string[][] = [],
    how: Record<string, string> = {},
    host = new Set<string>();
  const group = (items: [Kind, string | undefined, string][], unsure = false) => {
    const g: string[] = [];
    for (const [kind, raw, label] of items) {
      const k = norm(kind, raw);
      if (k && !how[k]) {
        g.push(k);
        how[k] = label;
        if (kind === "host" || unsure) host.add(k);
      }
    }
    if (g.length) groups.push(g);
  };
  // Preserve quotes on the last argument when reading a command.
  const { words: tok, complete } = shellWords(trimWs(input).replace(/^\x60+|\x60+$/g, ""));
  const cmd = tok[0]?.toLowerCase() ?? "";
  // Only a plain command is read exactly. An escape, a line break (several commands), a control or non-ASCII character, or any shell syntax ($( ), `, ;, |, &, <, >,
  // globs and brackets, braces, comments) can change what actually runs, so whatever is read from such a command is only a candidate.
  const plain = complete && !s.includes("\\") && !/[^\x20-\x7e\t]/.test(s) && !/[$`;|&<>(){}*?!\[\]#]/.test(s);
  // With --package, --from or --spec the word that runs is a program name, which any package on PATH may provide
  // (npx --package=@playwright/mcp -- mcp may start another server): such a command is only a candidate.
  // npm and uv also read options written after the package name (npm exec fetch --package=other): those make it a candidate
  const optionAfter = (at: number) => {
    const end = tok.indexOf("--", at);
    return tok.slice(at + 1, end < 0 ? tok.length : end).some((t) => t.startsWith("-"));
  };
  const install = installArgs(cmd, tok);
  if (install && install.packages.length > MAX_INSTALL_TARGETS)
    return { groups, how, host, targetLimit: MAX_INSTALL_TARGETS };
  if (NPM_ALIAS.test(s)) return { groups, how, host, npmAlias: true };
  if (install) {
    const { pip, packages, unsure } = install;
    group(
      packages.map((pkg) => (pip ? ["pypi", pkg, "PyPI package"] : ["npm", pkg, "npm package"])),
      unsure || !plain,
    );
  } else if (
    ["npx", "bunx", "pnpx"].includes(cmd) ||
    (cmd === "pnpm" && tok[1] === "dlx") ||
    (cmd === "npm" && ["exec", "x"].includes(tok[1]))
  ) {
    const { value, at, opts, unsure } = positional(
      tok,
      ["npx", "bunx", "pnpx"].includes(cmd) ? 1 : 2,
      NPX_VAL,
      NPX_SURE,
    );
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
  } else if (
    (cmd === "docker" || cmd === "podman") &&
    (tok[1] === "run" || (tok[1] === "container" && tok[2] === "run"))
  ) {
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
      else if (!first.includes(".") && s.split("/").length === 2)
        group([
          ["gh", s, "GitHub repository"],
          ["oci", s, "container image"],
        ]);
      else if (first.includes(".")) {
        group([
          ["oci", s, "container image"],
          ["url", s, "remote URL"],
        ]);
        group([["host", s, "host"]]);
      }
    } else {
      group([
        ["npm", s, "npm package"],
        ["pypi", s, "PyPI package"],
        ["oci", s, "container image"],
      ]);
      if (s.includes(".")) group([["host", s, "host"]]);
    }
  }
  return { groups, how, host };
}
