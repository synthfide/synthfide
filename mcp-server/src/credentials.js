const PEM = /-----BEGIN [A-Z ]*PRIVATE KEY-----[^]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)/g;
const URL_CREDENTIALS = /((?:\w+:)?\/\/)[^\s/]*@/g;
const SECRET = [
  /\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}/g, /\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{10,}/g, /\b(?:glpat|glptt|gldt)-[A-Za-z0-9_-]{20,}/g, /\b(?:npm|hf|dop_v1|shpat|shpss)_[A-Za-z0-9]{20,}/g, /\bgh[pousr]_[A-Za-z0-9]{20,}/g, /\bgithub_pat_[A-Za-z0-9_]{20,}/g, /\bxox[abprs]-[A-Za-z0-9-]{10,}/g,
  /\bAKIA[0-9A-Z]{16}\b/g, /\bAIza[0-9A-Za-z_-]{30,}/g, /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}/g, // JWT
  /\b(?:0x)?[0-9a-fA-F]{64}\b/g, // raw private keys
  /\b[A-Za-z0-9+/_-]{40,}={0,2}/g, // any other long opaque string
];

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

// Only the runtime's own user option denotes UID:GID or user:group.
// Keep checking the command after the image (e.g. curl -u), and all other rules see the original line.
function userPassword(line) {
  if (!USER_PASSWORD.test(line)) return false;
  const run = /^(?:docker|podman)\s+(?:container\s+)?run\s+(.+)$/i.exec(line);
  if (!run) return true;
  const args = run[1].match(/"[^"]*"|'[^']*'|\S+/g) || [];
  for (let i = 0; i < args.length; i++) {
    const option = args[i], key = option.split("=")[0];
    if (CONTAINER_FLAGS.includes(option)) continue;
    if (!CONTAINER_VALUES.includes(key)) break;
    const start = i;
    const value = option.includes("=") ? option.slice(key.length + 1) : args[++i];
    if (!value || value.startsWith("-")) break;
    if ((key === "-u" || key === "--user") && /^(["']?)\w[\w.-]*:\w[\w.-]*\1$/.test(value)) {
      args[start] = "";
    }
  }
  return USER_PASSWORD.test(args.join(" "));
}

const decode1 = (line) => line.replace(/%([0-9a-f]{2})/gi, (_, h) => String.fromCharCode(parseInt(h, 16)));
const decoded = (line) => decode1(decode1(line)); // also double-encoded text
const credentialLine = (line) => [line, decoded(line)].some((l) => KEY_LINE.test(l) || SCHEME_LINE.test(l) || OTHER_LINES.some((re) => re.test(l)) || userPassword(l));

const githubSSH = /^ssh:\/\/git@github\.com\/[\w-]+\/[\w.-]+$/i;

// Split only complete scoped npm specs. A slash in an arbitrary opaque key is still part of the key.
const scopedPackage = /(^|\s)(?:--package=|-p=)?(["']?)@[a-z0-9~-][a-z0-9._~-]*\/[a-z0-9~][a-z0-9._~-]*(?:@[\w.^~-]+)?\2(?=\s|$)/g;

// Search also refuses incomplete keys and command options before dropping any arguments.
function lookupCredential(v) {
  // A public GitHub address has separate host, owner and project names.
  const parts = v.replace(/^((?:(?:https?:\/\/)?(?:www\.)?github\.com(?::443)?\/|(?:ssh:\/\/)?git@github\.com[:/])[\w-]+\/)/i,
    prefix => prefix.replace(/\//g, " ")).replace(scopedPackage, spec => spec.replace("/", " "));
  const lower = parts.toLowerCase();
  return credentialLine(v) || v.search(PEM) >= 0
    || (v.search(URL_CREDENTIALS) >= 0 && !githubSSH.test(v))
    || SECRET.some(re => parts.search(re) >= 0 || lower.search(re) >= 0)
    || /(?:^|[^a-z0-9])(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|AKIA[A-Z0-9]{12}|\bBearer\s+|Basic\s+[a-z\d+/]+=|-----BEGIN .*PRIVATE KEY)/i.test(v)
    || /(?:^|[^a-z0-9])[\w-]*(?:key|token|password|passwd|pwd|secret|auth(?:orization)?|cookie|credential)[\w-]*["']?\s*[:=]/i.test(v)
    || /(?:^|\s|["'])--?[\w-]*(?:key|token|password|passwd|pwd|secret|auth|cookie|credential|header)[\w-]*(?:[=\s"']|$)/i.test(v)
    || /(?:^|\s|["'])[a-z_]\w*=(?!=)|\/(?:tokens?|keys?|secrets?|auth|password)\/|(?:^|\s)-H\s*["']?\S+:/i.test(v);
}

function sensitive(value) {
  const v = credentialText(value);
  if (lookupCredential(v)) return true;
  if (!v.includes("%")) return false;
  if (lookupCredential(decoded(v))) return true;
  try { return lookupCredential(credentialText(decodeURIComponent(v))); } catch { return false; }
}

export { PEM, URL_CREDENTIALS, SECRET, credentialText, decoded, credentialLine, sensitive };
