import { norm } from "./normalize.js";

const URL_CREDENTIALS = /((?:\w+:)?\/\/)[^\s/]*@/g;
const EXPLICIT = [
  /\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}/g, /\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{10,}/g, /\b(?:glpat|glptt|gldt)-[A-Za-z0-9_-]{20,}/g, /\b(?:npm|hf|dop_v1|shpat|shpss)_[A-Za-z0-9]{20,}/g, /\bgh[pousr]_[A-Za-z0-9]{20,}/g, /\bgithub_pat_[A-Za-z0-9_]{20,}/g, /\bxox[abprs]-[A-Za-z0-9-]{10,}/g,
  /\bAKIA[0-9A-Z]{16}\b/g, /\bAIza[0-9A-Za-z_-]{30,}/g, /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}/g, // JWT
  /\b0x[0-9a-fA-F]{64}\b/g, // raw private keys
];
const credentialText = (text) => text.normalize("NFC").replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]/g, "");

const KEYWORD = String.raw`(?:pass(?:word|phrase|wd)?|pwd|secrets?|(?:access|refresh|auth|api|id|session)?[_ -]?tokens?(?:[_ -]?id)?|(?:api|access|secret|signing|encryption)[_ -]?keys?|private[_ -]?keys?|client[_ -]?secret|auth(?:orization)?|credentials?|cookies?|session(?:[_ -]?id)?|mnemonic|seed[_ -]?phrase|otp|pin|passcode|x-[a-z-]*(?:key|token|auth))`;
const KEY_LINE = new RegExp(String.raw`(?:^|[^a-z0-9])${KEYWORD}["'”’」』\\\]\s]*(?:[:=：]|%3d)|--${KEYWORD}[\s=]`, "i");
// A bare "Basic search" is prose. Accept the Basic scheme with a base64 value.
const BASIC = /\bbasic\s+["']?(?:[a-z0-9+/]{4})*(?:[a-z0-9+/]{4}|[a-z0-9+/]{2}==|[a-z0-9+/]{3}=)(?=$|[\s"'])/i;
const OTHER_LINES = [
  /\b(?:bearer|digest|apikey)\s+\S|\btoken\s+\S*\d/i,
  /\b[A-Z0-9_]*(?:PASSWORD|PASSWD|PWD|SECRET|TOKEN|KEY|CREDENTIALS?)[A-Z0-9_]*\s*=/,          // environment variables
  /\b[a-z]+(?:[A-Z][a-z]*)*(?:Key|Secret|Token|Password|Passwd|Credentials?)(?:[A-Z][a-z]*)*["'\\\]\s]*[:=]/, // accessKeyId=, secretAccessKey:
  /(?:密码|口令|密钥|私钥|助记词|验证码|令牌|动态码)\s*(?:[:：=]|(?:是|为)\s*[\x21-\x7e]{4,})/,              // 密码：…, 密码是 Demo123 (not 密码是错的)
  // "my password is sunshine", but not "my password was rejected"
  /\b(?:my|our)\s+(?:password|passcode|passphrase|pin)\s+(?:is|was)\s+(?!(?:not|never|no|rejected|refused|wrong|incorrect|invalid|correct|right|ok|fine|expired|reset|changed|lost|forgotten|missing|empty|blank|too|being|still|accepted|saved|stored|shown|visible|hidden|required|the|a|an|in|on|at|from|for|set|sent)\b)\S/i,
  /\b(?:mysql|mariadb|mongo\w*|psql|redis-cli)\b.*\s-(?:p\S|a\s+\S)/i,                                 // mysql -pX, redis-cli -a X
];
const CONTAINER_FLAGS = "-i -t -it -ti -d --rm --init --interactive --tty --detach".split(" ");
const CONTAINER_VALUES = "-e --env --env-file -v --volume -p --publish --name --network --net -w --workdir -u --user --pull --platform -m --memory --cpus --restart -l --label --add-host".split(" ");

// validate-npm-package-name (validForNewPackages), for registry names without a version.
const RESERVED_NAMES = new Set([
  "node_modules", "favicon.ico", "assert", "async_hooks", "buffer", "child_process", "cluster", "console", "constants",
  "\x63rypto", "dgram", "diagnostics_channel", "dns", "domain", "events", "fs", "http", "http2", "https", "inspector",
  "module", "net", "os", "path", "perf_hooks", "process", "punycode", "querystring", "readline", "repl", "stream",
  "string_decoder", "sys", "timers", "tls", "trace_events", "tty", "url", "util", "v8", "vm", "wasi", "worker_threads", "zlib",
]);
function npmPackage(spec) {
  const match = /^((?:@[a-z0-9._~-]+\/[a-z0-9_-]|[a-z0-9])[a-z0-9._-]*)(?:@[\w.~-]+)?$/.exec(spec);
  return match && match[1].length <= 214 && !RESERVED_NAMES.has(match[1]) && norm("npm", spec);
}

const INSTALLERS = new Set([
  "npx", "bunx", "pnpx", "npm x", "npm exec", "npm i", "npm install", "pnpm dlx", "pnpm add", "yarn dlx", "yarn add",
  "uvx", "uv tool run", "pipx run", "pip install", "pip3 install", "docker run", "docker container run", "podman run", "podman container run",
]);

// Only the normalized key supplies the identifier. Preserve selector syntax so the
// server still treats an explicitly selected package as a candidate.
function installCommand(words) {
  let cmd = "", start = 0;
  while (start < 3 && start < words.length && !INSTALLERS.has(cmd)) {
    cmd += (start ? " " : "") + words[start++].toLowerCase();
  }
  if (!INSTALLERS.has(cmd) || start === words.length) return null;
  const docker = /^(docker|podman)/.test(cmd), python = /^(uv|pip)/.test(cmd);
  let flags, values = [], selector;
  if (docker) {
    flags = CONTAINER_FLAGS;
    values = CONTAINER_VALUES;
  } else if (/^uv/.test(cmd)) {
    flags = "-q --quiet --offline --isolated --no-cache --refresh".split(" ");
    values = ["--python", "-p"]; selector = "--from";
  } else if (cmd === "pipx run") {
    flags = "-q --quiet -v --verbose".split(" "); values = ["--python"]; selector = "--spec";
  } else if (python) {
    flags = "-U --upgrade -q --quiet -v --verbose --user --no-cache-dir --no-deps".split(" ");
  } else if (/ (i|install|add)$/.test(cmd)) {
    flags = "-g --global -D --save-dev -S --save -E --save-exact --no-save --silent".split(" ");
  } else {
    flags = ["-y", "--yes", "-q", "--quiet"]; selector = "--package";
  }
  let positional = -1, explicit = -1, spec = "", end = false;
  for (let i = start; i < words.length; i++) {
    const t = words[i];
    if (!end && t === "--") { end = true; continue; }
    if (!end && t.startsWith("-")) {
      if (flags.includes(t)) continue;
      if (t === "--browser" && cmd === "npx" && positional >= 0) {
        if (!/^(chromium|firefox|webkit|chrome|msedge)$/.test(words[++i])) return { target: "" };
        continue;
      }
      const eq = t.indexOf("="), key = eq < 0 ? t : t.slice(0, eq);
      const pick = selector && (key === selector || (key === "-p" && cmd === "npx"));
      if (!pick && !values.includes(key)) return { target: "" };
      const value = eq < 0 ? words[++i] : t.slice(eq + 1);
      if (!value || value.startsWith("-")) return { target: "" };
      if (pick) {
        if (explicit >= 0 || positional >= 0) return { target: "" };
        explicit = i; spec = value;
      }
      continue;
    }
    if (cmd === "npx" && positional >= 0) continue;
    if (positional >= 0 || !t || t.startsWith("-")) return { target: "" };
    positional = i;
    if (explicit < 0) spec = t;
    if (docker) break;
  }
  const key = docker ? /^[\w][\w.-]*(?:\/[\w.-]+)*(?::[\w.-]+)?$/.test(spec) && norm("oci", spec)
    : python ? /^[\w][\w.-]*(?:==[\w.+-]+)?$/.test(spec) && norm("pypi", spec) : npmPackage(spec);
  if (!key) return { target: "" };
  const launcher = docker ? "docker run " : cmd === "pipx run" && explicit >= 0 ? "pipx run " : python ? "uvx " : "npx ";
  const id = key.slice(key.indexOf(":") + 1);
  if (docker && norm("oci", id) !== key) return { target: "" };
  const target = launcher + (explicit >= 0 ? selector + "=" : "") + id;
  return { target, key };
}

const SINGLE_URL = /^(?:https?:\/\/|ssh:\/\/git@github\.com\/)\S*$/i;
const githubSSH = /^ssh:\/\/git@github\.com\/[\w-]+\/[\w.-]+$/i;

function parseInput(line) {
  line = line.trim();
  if (/(?:^|[^a-z0-9])[a-z]:[\\/]/i.test(line) || /["'\\\x60$;|<>(){}*!\[\]]/.test(line))
    return { dirty: true };
  // Query and fragment delimiters belong to a standalone URL, never to a command.
  if (SINGLE_URL.test(line) && !line.split(/[?#]/, 1)[0].includes("&")) return { target: null };
  if (!/^[A-Za-z0-9@/._:=+~ -]+$/.test(line)) return { dirty: true };
  return installCommand(line.split(/ +/)) || { target: null };
}

// This scan only chooses the prompt. Quoted or escaped arguments can never
// supply a lookup target, even if they belong to a container runtime.
function userOption(line) {
  const container = /^(?:docker|podman)\s+(?:container\s+)?run\s+/i.exec(line);
  if (container) {
    line = line.slice(container[0].length);
    // Mask spaces without shifting offsets. Skip runtime options, then inspect
    // the original tail, including commands embedded inside quoted arguments.
    const masked = line.replace(/\\ |"[^"]*"|'[^']*'/g, part => part.replace(/\s/g, "_"));
    const words = [...masked.matchAll(/\S+/g)];
    let i = 0;
    while (i < words.length) {
      const opt = words[i][0].replace(/["'\\]/g, ""), key = opt.split("=", 1)[0];
      if (CONTAINER_FLAGS.includes(opt)) i++;
      else if (CONTAINER_VALUES.includes(key)) i += opt.includes("=") ? 1 : 2;
      else break;
    }
    line = line.slice(words[i]?.index ?? line.length);
  }
  const pip = !container && /^pip3?\s+install\s+/i.test(line);
  let curl = false;
  for (const word of line.replace(/["'\\]/g, "").split(/[\s;|&]+/)) {
    if (/(?:^|\/)curl(?:\.exe)?$/i.test(word)) curl = true;
    if (pip && !curl && word === "--user") continue;
    if (/^(?:-u|--user(?:=|$))/.test(word) || (curl && /^-[a-zA-Z0-9]+u/.test(word))) return true;
  }
  return false;
}

const decode1 = (line) => line.replace(/%([0-9a-f]{2})/gi, (_, h) => String.fromCharCode(parseInt(h, 16)));
const decoded = (line) => decode1(decode1(line)); // also double-encoded text
function explicitCredential(v) {
  const lower = v.toLowerCase();
  return KEY_LINE.test(v) || BASIC.test(v) || OTHER_LINES.some(re => re.test(v))
    || (v.search(URL_CREDENTIALS) >= 0 && !githubSSH.test(v))
    || /(?:^|\s|=)[^\s/:@]+:[^\s/@]+@[^\s/]+/.test(v)
    || EXPLICIT.some(re => v.search(re) >= 0 || lower.search(re) >= 0)
    || /(?:^|[^a-z0-9])(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|AKIA[A-Z0-9]{12}|-----BEGIN .*PRIVATE KEY)/i.test(v)
    || /(?:^|[^a-z0-9])(?:key|apikey|accesstoken|authtoken|clientsecret)["']?\s*[:=]/i.test(v)
    || /(?:^|\s|["'])--?(?:[\w-]*[-_])?(?:key|token|password|passwd|pwd|secret|auth|cookie|credential|header)(?:[=\s"']|$)/i.test(v)
    || /\/(?:tokens?|keys?|secrets?|auth|password)\/|(?:^|\s)-H\s*["']?\S+:/i.test(v);
}

function sensitive(value) {
  const check = line => explicitCredential(line) || userOption(line)
    || (/["'\\]/.test(line) && explicitCredential(line.replace(/["'\\]/g, "")));
  const line = credentialText(value);
  if (check(line)) return true;
  if (!line.includes("%")) return false;
  if (check(decoded(line))) return true;
  try { return check(credentialText(decodeURIComponent(line))); } catch { return false; }
}

export { sensitive, parseInput };
