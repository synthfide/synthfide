const PEM = /-----BEGIN [A-Z ]*PRIVATE KEY-----[^]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)/g;
const URL_CREDENTIALS = /((?:\w+:)?\/\/)[^\s/]*@/g;
const EXPLICIT = [
  /\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}/g, /\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{10,}/g, /\b(?:glpat|glptt|gldt)-[A-Za-z0-9_-]{20,}/g, /\b(?:npm|hf|dop_v1|shpat|shpss)_[A-Za-z0-9]{20,}/g, /\bgh[pousr]_[A-Za-z0-9]{20,}/g, /\bgithub_pat_[A-Za-z0-9_]{20,}/g, /\bxox[abprs]-[A-Za-z0-9-]{10,}/g,
  /\bAKIA[0-9A-Z]{16}\b/g, /\bAIza[0-9A-Za-z_-]{30,}/g, /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}/g, // JWT
  /\b(?:0x)?[0-9a-fA-F]{64}\b/g, // raw private keys
];
const OPAQUE = /\b[A-Za-z0-9+/_-]{40,}={0,2}/g;
const SECRET = [...EXPLICIT, OPAQUE];

const credentialText = (text) => text.normalize("NFC").replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]/g, "");

// A line that looks like it carries a credential is removed whole, with any lines that continue it (indented, or
// inside a quote it opened). Rules that try to find where a secret ends inside a line always miss a form.
const KEYWORD = String.raw`(?:pass(?:word|phrase|wd)?|pwd|secrets?|(?:access|refresh|auth|api|id|session)?[_ -]?tokens?(?:[_ -]?id)?|(?:api|access|secret|signing|encryption)[_ -]?keys?|private[_ -]?keys?|client[_ -]?secret|auth(?:orization)?|credentials?|cookies?|session(?:[_ -]?id)?|mnemonic|seed[_ -]?phrase|otp|pin|passcode|x-[a-z-]*(?:key|token|auth))`;
const KEY_LINE = new RegExp(String.raw`(?:^|[^a-z0-9])${KEYWORD}["'”’」』\\\]\s]*(?:[:=：]|%3d)|--${KEYWORD}[\s=]`, "i");
// an auth scheme in any case, then a value that looks like a credential: a digit or symbol, a lower-case letter
// followed by a capital (as in base64), or 20 characters or more. "Basic search" and "token limits" stay.
const ci = (w) => [...w].map((c) => `[${c}${c.toUpperCase()}]`).join("");
const SCHEME_LINE = new RegExp(String.raw`\b(?:${["bearer", "basic", "digest", "token", "apikey"].map(ci).join("|")})\s+["']?(?=\S*(?:[0-9._~+/=!-]|[a-z][A-Z])|\S{20})\S{6,}`);
const OTHER_LINES = [
  /\b(?:bearer|digest|apikey)\s+\S{6,}/i,
  /\b[A-Z0-9_]*(?:PASSWORD|PASSWD|PWD|SECRET|TOKEN|KEY|CREDENTIALS?)[A-Z0-9_]*\s*=/,          // environment variables
  /\b[a-z]+(?:[A-Z][a-z]*)*(?:Key|Secret|Token|Password|Passwd|Credentials?)(?:[A-Z][a-z]*)*["'\\\]\s]*[:=]/, // accessKeyId=, secretAccessKey:
  /(?:密码|口令|密钥|私钥|助记词|验证码|令牌|动态码)\s*(?:[:：=]|(?:是|为)\s*[\x21-\x7e]{4,})/,              // 密码：…, 密码是 Demo123 (not 密码是错的)
  new RegExp(String.raw`\b(?:${["password", "passcode", "passphrase", "pin", "otp", "token", "api key", "secret"].map(ci).join("|")})\s+(?:${ci("is")}|${ci("was")}|=)\s+["']?(?=\S*(?:\d|[a-z][A-Z]|[^\w\s"'.,!?]))\S{4,}`), // "my password is Demo123", not "the token is missing"
  // "my password is sunshine", but not "my password was rejected"
  /\b(?:my|our)\s+(?:password|passcode|passphrase|pin)\s+(?:is|was)\s+(?!(?:not|never|no|rejected|refused|wrong|incorrect|invalid|correct|right|ok|fine|expired|reset|changed|lost|forgotten|missing|empty|blank|too|being|still|accepted|saved|stored|shown|visible|hidden|required|the|a|an|in|on|at|from|for|set|sent)\b)\S/i,
  /\b(?:mysql|mariadb|mongo\w*|psql|redis-cli)\b.*\s-(?:p\S|a\s+\S)/i,                                 // mysql -pX, redis-cli -a X
];
const USER_PASSWORD = /(?:^|\s)(?:-u|--user)[\s=]*[^\s:]+:\S/;
const CONTAINER_FLAGS = "-i -t -it -ti -d --rm --init --interactive --tty --detach".split(" ");
const CONTAINER_VALUES = "-e --env --env-file -v --volume -p --publish --name --network --net -w --workdir -u --user --pull --platform -m --memory --cpus --restart -l --label --add-host".split(" ");

// Keep adjacent quoted and unquoted fragments in one argument, including --option="value".
function shellWords(line) {
  const words = [];
  let word = "", quote = "", started = false;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (!quote && /[ \t\n]/.test(c)) {
      if (started) words.push(word);
      word = ""; started = false;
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

// validate-npm-package-name (validForNewPackages), for registry names without a version.
const RESERVED_NAMES = new Set([
  "node_modules", "favicon.ico", "assert", "async_hooks", "buffer", "child_process", "cluster", "console", "constants",
  "\x63rypto", "dgram", "diagnostics_channel", "dns", "domain", "events", "fs", "http", "http2", "https", "inspector",
  "module", "net", "os", "path", "perf_hooks", "process", "punycode", "querystring", "readline", "repl", "stream",
  "string_decoder", "sys", "timers", "tls", "trace_events", "tty", "url", "util", "v8", "vm", "wasi", "worker_threads", "zlib",
]);
function npmPackage(spec) {
  const match = /^((?:@[a-z0-9._~!'()*-]+\/[a-z0-9_-]|[a-z0-9])[a-z0-9._-]*)(?:@([\w.^~-]+))?$/.exec(spec);
  if (!match || match[1].length > 214 || RESERVED_NAMES.has(match[1])) return false;
  const archive = /\.(?:tgz|tar\.gz|tar)$/i;
  return (spec.startsWith("@") || !archive.test(match[1])) && !archive.test(match[2] || "");
}

const INSTALLERS = new Set([
  "npx", "bunx", "pnpx", "npm x", "npm exec", "npm i", "npm install", "pnpm dlx", "pnpm add", "yarn dlx", "yarn add",
  "uvx", "uv tool run", "pipx run", "pip install", "pip3 install", "docker run", "docker container run", "podman run", "podman container run",
]);

// Keep argument positions until the whole command has been validated. Only the selected
// package/image and the runtime's own user values can skip the generic heuristics.
function installCommand(line, words, complete) {
  let cmd = "", start = 0;
  while (start < 3 && start < words.length && !INSTALLERS.has(cmd)) {
    if (/\s/.test(words[start])) return null;
    cmd += (start ? " " : "") + words[start++].toLowerCase();
  }
  if (!INSTALLERS.has(cmd) || (complete && start === words.length)) return null;
  if (!complete || /[^\x20-\x7e\t]|[$\x60;|&<>(){}*?!\[\]#]/.test(line)) return { target: "" };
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
  const exempt = new Set();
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
      } else if (docker && (key === "-u" || key === "--user") && /^\w[\w.-]*(?::\w[\w.-]*)?$/.test(value)) {
        exempt.add(i);
      }
      continue;
    }
    if (cmd === "npx" && positional >= 0) continue;
    if (positional >= 0 || !t || t.startsWith("-")) return { target: "" };
    positional = i;
    if (explicit < 0) spec = t;
    if (docker) break;
  }
  const valid = docker ? /^[\w][\w.-]*(?:\/[\w.-]+)*(?::[\w.-]+)?$/.test(spec)
    : python ? /^[\w][\w.-]*(?:==[\w.+-]+)?$/.test(spec) : npmPackage(spec);
  if (!valid) return { target: "" };
  if (!python) exempt.add(explicit >= 0 ? explicit : positional);
  const launcher = docker ? "docker run " : cmd === "pipx run" && explicit >= 0 ? "pipx run " : python ? "uvx " : "npx ";
  return { target: launcher + (explicit >= 0 ? selector + "=" + spec : spec), exempt };
}

function parseInput(line) {
  const { words, complete } = shellWords(line);
  const command = installCommand(line, words, complete);
  const joined = words.join(" ");
  const ordinary = command?.exempt ? words.map((w, i) => command.exempt.has(i) ? "…" : w).join(" ") : joined;
  return { line, joined, ordinary, target: command?.target ?? null };
}

const decode1 = (line) => line.replace(/%([0-9a-f]{2})/gi, (_, h) => String.fromCharCode(parseInt(h, 16)));
const decoded = (line) => decode1(decode1(line)); // also double-encoded text
function markedLine(v) {
  return KEY_LINE.test(v) || SCHEME_LINE.test(v) || OTHER_LINES.some(re => re.test(v));
}

function userPassword(input) {
  return USER_PASSWORD.test(input.ordinary) || (!input.target && USER_PASSWORD.test(input.line));
}

function credentialLine(line) {
  const check = (v) => {
    const input = parseInput(v);
    return markedLine(v) || markedLine(input.joined) || userPassword(input);
  };
  return check(line) || (line.includes("%") && check(decoded(line)));
}

const githubSSH = /^ssh:\/\/git@github\.com\/[\w-]+\/[\w.-]+$/i;

// Explicit formats are checked even inside a selected target or container user value.
function explicitCredential(v) {
  const lower = v.toLowerCase();
  return markedLine(v) || v.search(PEM) >= 0
    || (v.search(URL_CREDENTIALS) >= 0 && !githubSSH.test(v))
    || /(?:^|[\s=])(?=[a-f\d]*[a-f])(?=[a-f\d]*\d)(?:[a-f\d]{2}){20,}(?=\s|$)/i.test(v) // standalone hex-encoded tokens
    || EXPLICIT.some(re => v.search(re) >= 0 || lower.search(re) >= 0)
    || /(?:^|[^a-z0-9])(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|AKIA[A-Z0-9]{12}|\bBearer\s+|Basic\s+[a-z\d+/]+=|-----BEGIN .*PRIVATE KEY)/i.test(v)
    || /(?:^|[^a-z0-9])[\w-]*(?:key|token|password|passwd|pwd|secret|auth(?:orization)?|cookie|credential)[\w-]*["']?\s*[:=]/i.test(v)
    || /(?:^|\s|["'])--?[\w-]*(?:key|token|password|passwd|pwd|secret|auth|cookie|credential|header)[\w-]*(?:[=\s"']|$)/i.test(v)
    || /(?:^|\s|["'])[a-z_]\w*=(?!=)|\/(?:tokens?|keys?|secrets?|auth|password)\/|(?:^|\s)-H\s*["']?\S+:/i.test(v);
}

function lookupCredential(input) {
  const { line, joined, ordinary } = input;
  if (userPassword(input) || explicitCredential(line) || (line !== joined && explicitCredential(joined))) return true;
  // Bare scoped names and public GitHub addresses still have separate path components.
  const parts = line.startsWith("@") && npmPackage(line) ? line.replace("/", " ") :
    ordinary.replace(/^((?:(?:https?:\/\/)?(?:www\.)?github\.com(?::443)?\/|(?:ssh:\/\/)?git@github\.com[:/])[\w-]+\/)/i,
      prefix => prefix.replace(/\//g, " "));
  return parts.search(OPAQUE) >= 0;
}

function sensitiveInput(input) {
  const v = credentialText(input.line);
  if (lookupCredential(input) || (v !== input.line && lookupCredential(parseInput(v)))) return true;
  if (!v.includes("%")) return false;
  if (lookupCredential(parseInput(decoded(v)))) return true;
  try { return lookupCredential(parseInput(credentialText(decodeURIComponent(v)))); } catch { return false; }
}

function sensitive(value) {
  return sensitiveInput(parseInput(value));
}

export { PEM, URL_CREDENTIALS, SECRET, credentialText, decoded, credentialLine, sensitive, shellWords };
