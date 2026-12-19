// Only public lookup targets leave this page. Names are matched against local lists.
(function(){
  /*rank:start*/
  // Search ranking: the brand's own server first,
  // then exact names, then names and titles that start with or contain what was typed, ignoring case, spaces and punctuation.
  function SF_rank(r,raw){var v=raw.trim().toLowerCase(),vn=v.replace(/[^a-z0-9\u4e00-\u9fff]/g,""),n=r[0].toLowerCase(),t=(r[1]||"").toLowerCase(),
    ns=n.split("/")[0],last=n.split("/").pop(),p=ns.split("."),brand=ns.indexOf("io.github.")===0?p[2]:(p[1]||p[0]),
    nn=n.replace(/[^a-z0-9]/g,""),tn=t.replace(/[^a-z0-9\u4e00-\u9fff]/g,""),ln=last.replace(/[^a-z0-9]/g,"");
    if(!vn)return -1;if(r[0]===raw.trim())return 0;
    var gen=/^(mcp|server|mcp-server)$/.test(last);
    if(brand&&brand.replace(/[^a-z0-9]/g,"")===vn)return 0.2;  // the brand's own servers, short brands too: com.stripe/mcp, com.stripe/payments, com.hp/x
    if(vn.length>=3&&brand){
      // a near brand (io.github.getsentry/sentry-mcp) comes next, never level with an exact one: io.github.stripeabc/mcp stays below com.stripe/mcp
      if((vn.indexOf(brand)===0&&ln.indexOf(vn)>=0)||(brand.length-vn.length<=3&&(brand.slice(-vn.length)===vn||brand.indexOf(vn)===0)&&(gen||ln.indexOf(vn)>=0)))return 0.3}
    if(n===v||last===v||ln===vn)return 0.5;if(tn===vn)return 1;if(brand===vn)return 1.2;
    if(ln.indexOf(vn)===0||tn.indexOf(vn)===0)return 2;if(nn.indexOf(vn)>=0||tn.indexOf(vn)>=0)return 3;return -1}
  // The bold line of a result: the title, or a short name when there is no title or it only repeats the name
  function SF_short(r){var t=(r[1]||"").trim();if(t&&t!==r[0])return t;var n=r[0],i=n.lastIndexOf("/"),ns=n.slice(0,i),last=n.slice(i+1),p=ns.split("."),
    brand=ns.indexOf("io.github.")===0?p[2]:(p[1]||p[0]);  // com.cloudflare.mcp/mcp -> Cloudflare
    return ns&&brand&&/^(mcp|server|mcp-server)$/i.test(last)?brand.charAt(0).toUpperCase()+brand.slice(1):last}
  /*rank:end*/

  var f=document.querySelector('.hsearch'), q=document.getElementById('hq'), ul=document.getElementById('hsug'),
      out=document.getElementById('hv'), examples=document.getElementById('examples');
  var legacy=!q&&document.getElementById('q');
  if(legacy){
    if(!legacy.form)return;
    q=legacy;f=q.form;ul=document.getElementById('results');out=document.getElementById('qs');
    examples=document.querySelector('.qtry')||document.createElement('div');
    f.dataset.root='../';
    q.dataset.en=q.dataset.zh=q.placeholder;
    f.classList.add('hsearch');
    ul.classList.add('hsug');
    f.appendChild(ul);
    ul.hidden=true
  }
  if(!f||!q||!ul||!out||!window.fetch||q.dataset.searchReady)return;
  q.disabled=false;
  f.querySelectorAll('button[type="submit"]').forEach(function(b){b.disabled=false});
  var tm,root=f.dataset.root,lang,W,seq=0,sug=0,asked=null,selected=null,composing=false;
  var LEVELS=/^(go|ok|look|stop|wait|pick|none)$/;
  var indexes={};

  function language(){
    lang=document.documentElement.lang==='zh-CN'?'zh':'en';
    q.placeholder=q.dataset[lang];
    q.setAttribute('aria-label',q.placeholder);
    function tr(en,zh){return lang==='zh'?zh:en}
    W={
      enterButton:tr("Check here","在此查询"),tools:tr("Tools","工具"),agents:tr("AI agents","智能体"),
      who:tr("Use a card address to check who sent an agent","用名片地址查谁派它来的"),
      kind:tr("What would you like to check?","你想查什么？"),
      tool:tr("Tool","工具"),agent:tr("AI agent card","智能体名片"),
      busy:tr("Checking…","正在查…"),err:tr("Could not check right now. Please try again later.","暂时查不了，请稍后再试。"),
      incomplete:tr("One list could not load. Type again to retry.","有一份名单暂时无法加载，请重新输入。"),
      enter:legacy?tr("Press Enter to check.","按回车查询。"):tr("Press Enter or tap Check.","按回车或点“查询”。"),
      none:tr("No match yet. Try a full name, website or install command.","暂时没找到。可以试试完整名称、官网地址或安装命令。"),
      card:tr("No public profile found for this card.","暂时没找到这张名片的公开档案。"),
      invalid:tr("Check the code or paste the full https card address without extra parameters.","请核对查询码，或粘贴不带额外参数的完整 https 名片地址。"),
      confirm:tr("Check this public project?","查询这个公开项目吗？"),
      github:tr("Paste the full GitHub project link or type the tool name.","请粘贴完整的 GitHub 项目链接，或输入工具名称。"),
      secret:tr("Remove any passwords, keys or tokens before checking. Your input stayed in this browser.","请先删掉密码、密钥或令牌再查。输入内容未发出。"),
      package:tr("Paste just the package name or a public link.","请只粘贴包名或公开链接。"),
      why:tr("See why","看依据"),copy:tr("Copy for your AI","复制给你的 AI"),copied:tr("Copied","已复制"),
      cfail:tr("Copy this text","请手动复制这段话"),src:tr("Synthfide check: ","Synthfide 查询："),
      more:tr(" Details: "," 详情："),o:tr(" (","（"),c:tr(")","）")
    }
  }
  language();
  // The directory sets the page language on the button. Read it as the click bubbles up.
  document.addEventListener('click',function(e){
    if(!e.target.closest('[data-set-lang]')){
      if(!e.target.closest('.hsearch'))hide();
      return
    }
    var previous=lang;
    language();
    if(previous===lang)return;
    if(asked!==null)send(asked);
    else if(!ul.hidden){
      var current=classify(q.value.trim());
      if(indexes.servers||indexes.agents||current.both||current.confirm)search(false);
      else message(current.error||W.enter)
    }
  });

  function el(tag,cls,txt){
    var e=document.createElement(tag);
    if(cls)e.className=cls;
    if(txt!=null)e.textContent=txt;
    return e
  }

  // Generated from mcp-server/src/normalize.js and credentials.js by mcp-score/site_search.py.
  /*credentials:start*/
/** Only space, tab, CR and LF are trimmed, as in lookup.py (String.trim() also removes U+FEFF and others; str.strip() does not).
 * @param {string} s */
const trimWs = (s) => s.replace(/^[ \t\r\n]+|[ \t\r\n]+$/g, "");
const NPM_NAME = /^(?:@[a-z0-9._~!'()*-]+\/[a-z0-9_~-]|[a-z0-9~])[a-z0-9._~-]*$/; // npm's own rules for a package name
const NPM_ALIAS = /@npm:/i;
const NPM_ARCHIVE = /\.(?:tgz|tar\.gz|tar)$/i;
const NPM_VERSION = /^(?:@[a-z0-9._^~<>=*+-]*)?$/; // a version, range or tag; not a URL, path or git spec
const PYPI_NAME = /^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?$/; // PEP 508 project name
const OCI_NAME = /^[a-z0-9][a-z0-9._-]*(?::[0-9]+)?(?:\/[a-z0-9][a-z0-9._-]*)*$/; // registry host[:port] and path, after tag and digest are removed
const URL_RE = /^(?:([a-z][a-z0-9+.-]*):\/\/)?(?:[^@/?#\s]*@)?([a-z0-9.-]+)(?::([0-9]{1,5}))?(\/[^?#\s]*)?(?:[?#]\S*)?$/i;
const PATH_OK = /^[A-Za-z0-9\-._~/%!$&'()*+,;=:@]*$/;
const DOT_SEG = /\/(?:\.|%2e){1,2}(?:\/|$)/i; // /./ and /../ change which path a URL means: such URLs are not read

/** [scheme, host, port, path] for an ASCII http(s) URL, with or without the scheme. No URL library, so lookup.py gives the same answer.
 * @param {string} raw @returns {[string, string, string, string] | undefined} */
function splitUrl(raw) {
  const s = trimWs(raw);
  if (!/^[\x20-\x7e]*$/.test(s) || s.includes("\\")) return undefined; // printable ASCII only, as in lookup.py; // a backslash is a path separator to browsers: http://evil.test\@github.com is evil.test
  const m = URL_RE.exec(s);
  if (!m) return undefined;
  const scheme = (m[1] || "https").toLowerCase(), host = m[2].toLowerCase(), port = m[3] || "", path = m[4] || "";
  if ((scheme !== "http" && scheme !== "https") || !host.includes(".") || host.startsWith(".") || host.endsWith(".") || host.includes("..") || !PATH_OK.test(path) || DOT_SEG.test(path)) return undefined;
  return [scheme, host, port, path];
}

/** Canonical key for one kind of identifier, or undefined.
 * @param {"name"|"npm"|"pypi"|"oci"|"gh"|"url"|"host"} kind
 * @param {string | null | undefined} raw */
function norm(kind, raw) {
  let s = trimWs(raw ?? "");
  if (!s) return undefined;
  switch (kind) {
    case "name": return "name:" + s.toLowerCase();
    case "npm": { // not \s: see lookup.py
      if (NPM_ALIAS.test(s)) return undefined;
      const m = /^(@[^/@ \t\r\n]+\/[^@ \t\r\n]+|[^@ \t\r\n/][^@ \t\r\n]*)(@.*)?$/s.exec(s.toLowerCase());
      // npm treats an unscoped archive name or an archive after @ as a local file.
      if (m && ((!m[1].startsWith("@") && NPM_ARCHIVE.test(m[1])) || NPM_ARCHIVE.test(m[2] ?? ""))) return undefined;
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

  /*credentials:end*/

  // Same secret hosts and path rules as reach.ts. Inspect the raw path before any URL normalization.
  function privateAddress(v){
    var parts=/^(?:https?:\/\/)?([^/?#\s]+)(.*)$/is.exec(v);
    if(!parts)return true;
    var host=parts[1].split(':')[0].toLowerCase().replace(/\.$/,''),path=parts[2]||'/';
    if(Array.from(v).length>512||/[?#%\\]/.test(path)||parts[1].includes('@'))return true;
    if(/^(hooks\.slack\.com|hooks\.zapier\.com)$|(^|\.)webhook\.office\.com$/.test(host))return true;
    if(/^(discord\.com|discordapp\.com|ptb\.discord\.com|canary\.discord\.com)$/.test(host)&&/^\/api\/(v\d+\/)?webhooks\//i.test(path))return true;
    // Only the canonical owner/project pair is public by shape. Keep secret words blocked.
    var project=/^https:\/\/github\.com\/[a-z0-9][a-z0-9-]{0,38}\/[\w.-]{1,100}$/i.test(v);
    return path.split('/').some(function(seg){
      return (!project&&(Array.from(seg).length>24||/[a-z0-9]{16}/i.test(seg)))||/[;=]/.test(seg)
        ||/(?:^|[^a-z0-9])(?:tokens?|secrets?|keys?|apikey|sig|signature|auth|jwt|hooks?|webhooks?|password|passwd|credentials?)(?:$|[^a-z0-9])/i.test(seg)
        ||!project&&(seg.match(/[a-z0-9]{12,}/ig)||[]).some(function(run){return /\d/.test(run)&&/[a-z]/i.test(run)})
    })
  }

  function classify(v){
    var input=extract(v);
    // A normalized spelling can itself have a token prefix (e.g. a PyPI underscore becomes a dash).
    var target=input.tool||input.agent||input.confirm;
    if(target&&target!==v&&sensitive(target))return {error:W.secret};
    return input
  }

  function extract(v){
    if(sensitive(v))return {error:W.secret};
    if(NPM_ALIAS.test(v)||v.length>4096)return {error:W.package};
    var input=parseInput(v);
    if(input.dirty)return {error:W.package};
    if(githubSSH.test(v))v=v.slice(6);
    if(/^synthfide:/i.test(v))return /^synthfide:[0-9a-f]{16}$/i.test(v)?{agent:v.toLowerCase()}:{error:W.invalid};
    var cmd=input.target;
    if(cmd!==null)return cmd?{tool:cmd}:{error:W.package};
    v=v.replace(/^(https?:\/\/)?(www\.)?github%2ecom(?=[:/]|$)/i,'$1$2github.com');
    var gh=/^(?:(?:https?:\/\/)?(?:www\.)?github\.com(?::443)?\/|git@github\.com[:/])([\w-]+)\/([\w.-]+)(?:[/?#]|$)/i.exec(v);
    if(gh){
      var repo='https://github.com/'+gh[1].toLowerCase()+'/'+gh[2].replace(/\.git$/i,'').toLowerCase();
      if(privateAddress(repo))return {error:W.secret};
      var projectKey=norm("gh",gh[1]+"/"+gh[2].replace(/\.git$/i,''));
      if(!projectKey||projectKey!==norm("gh",repo))return {error:W.github};
      var unclear=[gh[1],gh[2]].some(function(part){
        return (part.match(/[a-z0-9]{12,}/ig)||[]).some(function(run){return /\d/.test(run)})
      });
      return unclear?{confirm:repo}:{tool:repo}
    }
    if(/^(?:https?:\/\/)?(?:www\.)?github\.com(?:[:/?#]|$)/i.test(v))return {error:W.github};
    var hasQuery=v.includes('?');
    var url=/^https?:\/\//i.test(v),card=/\.json\/*(?:$|[?#])|\/(?:\.well-known\/agent(?:-card)?|agent-card)\/*(?:$|[?#])/i.test(v);
    if(url||/^(?:[a-z0-9-]+\.)+[a-z0-9-]+\.?(?::\d*)?(?:\/|$)/i.test(v)){
      // Strip public campaign tags on tool links before checking or retaining the target.
      if(!card)v=v.replace(/\?utm(?:_\w+)?=[\w.-]+(?:&utm_\w+=[\w.-]+)*$/i,'');
      if(privateAddress(v))return {error:W.secret}
    }
    var web=/^(?:https?:\/\/)?((?:[a-z0-9-]+\.)+[a-z0-9-]+\.?)(?::(\d*))?(\/[^\s?#\\]*)?$/i.exec(v);
    if(web&&web[2]===''&&!/^https:\/\//i.test(v))return {error:W.invalid};
    var canBeCard=web&&/^https:\/\//i.test(v)&&(!web[2]||+web[2]===443)
      &&/^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?\.?$/i.test(web[1]);
    // The card service treats path case and trailing slashes as significant.
    var address=canBeCard?'https://'+web[1].toLowerCase().replace(/\.$/,'')+(web[3]||''):null;
    if(card)return address?{agent:address,card:true}:{error:W.invalid};
    if(/^(?:@[\w.-]+\/[\w.-]+(?:@[\w.~-]+)?|[\w.-]+@[\w.~-]+|(?:mcp-|[\w-]+-mcp(?:-|$))[\w-]*)$/i.test(v)){
      var npm=norm('npm',v);
      if(!npm)return {error:W.package};
      var pkg=npm.slice(4);
      return {tool:pkg.startsWith('@')||!v.includes('@')?pkg:'npx '+pkg}
    }
    if(/^[\w.-]+==[\w.~-]+$/.test(v)){
      var py=norm('pypi',v);
      return py?{tool:'uvx '+py.slice(5)}:{error:W.package}
    }
    if(/^[\w.-]+\/[\w.-]+(?:[:@][\w.-]+)?$/.test(v)){
      var image=norm('oci',v);
      if(!image)return {error:W.package};
      return {tool:/[:@]/.test(v)?'docker run '+image.slice(4):norm('name',v).slice(5)}
    }
    if(web){
      if(web[3]&&web[3]!=='/'){
        var key=norm('url',v);
        if(!key)return {error:W.invalid};
        var tool=(key.startsWith('url:http://')?'':'https://')+key.slice(4);
        if(address&&!hasQuery)return {both:true,tool:tool,agent:address,card:true};
        return {tool:tool}
      }
      return {word:web[1].replace(/\.$/,'').toLowerCase(),domain:true}
    }
    if(url)return {error:W.invalid};
    if(/[\/@=]/.test(v))return {error:W.package};
    return {word:v.toLowerCase()}
  }

  // This is the complete transferable state. Local matching text has no target.
  function queryFor(input,kind){
    if(input.both&&kind!=='tool'&&kind!=='agent')return null;
    if(input.agent&&kind!=='tool')return {value:input.agent,kind:'agent',card:!!input.card};
    if(input.tool)return {value:input.tool,kind:'tool'};
    if(input.confirm&&kind==='tool')return {value:input.confirm,kind:'tool'};
    return null
  }
  function send(query){
    asked=query;
    if(query.kind==='agent')agentCheck(query);
    else check(query.value)
  }

  function load(key){
    if(!indexes[key]){
      var path=key==='agents'?'agents/api/suggest.json':'mcp/api/index.json';
      indexes[key]=fetch(root+path).then(function(r){
        if(key==='agents'&&r.status===404)return undefined;
        if(!r.ok)throw Error();
        return r.json()
      }).then(function(d){
        if(key==='agents'&&d===undefined)return null;
        if(!d||!Array.isArray(d[key]))throw Error();
        var hasAliases=Array.isArray(d.fields)&&d.fields[6]==='aliases';
        if(d[key].some(function(r){
          return !Array.isArray(r)||!r[0]||typeof r[0]!=='string'||(r[1]!=null&&typeof r[1]!=='string')
            ||(key==='agents'&&r.length!==2)
            ||(key==='servers'&&(r.length>6||hasAliases)&&(!Array.isArray(r[6])||r[6].some(function(x){return typeof x!=='string'})))
        }))throw Error();
        return d[key]
      }).catch(function(e){delete indexes[key];throw e})
    }
    return indexes[key]
  }

  function matches(rows,query,agents){
    var hits=[], word=query.word;
    rows.forEach(function(r){
      var id=r[0], name=agents?(r[1]||id):SF_short(r);
      var ns=id.split('/')[0].toLowerCase(),parts=ns.split('.');
      var brand=parts[ns.startsWith('io.github.')?2:1];
      var host=agents||!query.domain?ns:parts.reverse().join('.');
      var aliases=!agents&&Array.isArray(r[6])?r[6]:[];
      var rank=agents?(id.toLowerCase().includes(word)||name.toLowerCase().includes(word)?1:-1):SF_rank(r,word);
      // Names on cards, tool titles and aliases are search hints, never proof of ownership.
      var exact=agents?query.domain&&host===word:
        id.toLowerCase()===word||(r[5]!==false&&(query.domain?host===word:brand===word));
      var claimed=aliases.includes(word)||name.toLowerCase()===word;
      if(query.domain){
        var bare=word.replace(/^www\./,'');
        function related(x){return x===bare||x.endsWith('.'+bare)}
        if(related(host)||aliases.some(related))rank=0;
        claimed=claimed||aliases.includes(bare)
      }
      if(claimed&&rank<0)rank=1;
      if(exact||rank>=0)hits.push({id:id,name:name,exact:!!exact,claimed:claimed,rank:rank,score:r[2]||0})
    });
    return hits.sort(function(a,b){return b.exact-a.exact||a.rank-b.rank||b.score-a.score})
  }

  function hide(){clearTimeout(tm);sug++;ul.hidden=true;ul.textContent=''}
  function noMatch(box,card){
    examples.hidden=false;
    var a=el('a',null,W.who+' →');
    a.href=root+'agents/'+(card?'?card='+encodeURIComponent(card):'')+'#who';
    box.appendChild(a)
  }
  function group(hits,agents){
    if(!hits.length)return;
    ul.appendChild(el('li','group',agents?W.agents:W.tools));
    hits.slice(0,3).forEach(function(hit){
      var li=el('li'),a=el('a');
      a.href=root+(agents?'agents/a/':'mcp/s/')+hit.id+'/';
      a.appendChild(el('b',null,hit.name));
      a.appendChild(el('small',null,hit.id));
      li.appendChild(a);
      if(!agents){
        var b=el('button','inline-check',W.enterButton);
        b.type='button';
        b.addEventListener('click',function(){choose(hit.name,hit.id)});
        li.appendChild(b)
      }
      ul.appendChild(li)
    })
  }
  function message(text){
    ul.textContent='';
    ul.hidden=false;
    return ul.appendChild(el('li','none',text))
  }
  function search(submit){
    hide();
    var v=q.value.trim(), mine=sug;
    if(composing||!v){if(submit)q.focus();return}
    var input=classify(v);
    if(input.error){message(input.error);return}
    if(submit&&selected&&selected.shown===v){send(selected.query);return}
    if(input.both||input.confirm){
      function run(kind){send(queryFor(input,kind))}
      if(submit&&asked&&queryFor(input,asked.kind)?.value===asked.value){send(asked);return}
      var row=message(input.confirm?W.confirm:W.kind);
      function option(label,run){
        var b=el('button','inline-check',label);
        b.type='button';
        b.addEventListener('click',function(){if(mine===sug&&q.value.trim()===v)run()});
        row.appendChild(b)
      }
      option(input.confirm?input.confirm.slice('https://github.com/'.length):W.tool,function(){run('tool')});
      if(input.both)option(W.agent,function(){run('agent')});
      return
    }
    if(input.tool||input.agent){
      if(!submit){message(W.enter);return}
      send(queryFor(input));
      return
    }
    if(!/[\p{L}\p{N}].*[\p{L}\p{N}]/u.test(input.word)){
      if(submit)noMatch(message(W.none));
      return
    }
    var tools=[],agents=[],pending=2,listError=false,missing=false;
    message(W.busy);
    function draw(){
      if(mine!==sug||q.value.trim()!==v)return;
      pending--;
      var all=tools.concat(agents), exact=all.filter(function(x){return x.exact});
      var conflict=tools.some(function(hit){return hit.claimed&&!hit.exact});
      if(submit&&!pending&&!listError&&!missing&&!conflict&&!(tools.length&&agents.length)&&exact.length===1){
        location.assign(root+(agents.length?'agents/a/':'mcp/s/')+exact[0].id+'/');
        return
      }
      ul.textContent='';
      group(tools,false);group(agents,true);
      if(pending||listError)ul.appendChild(el('li','none',listError?W.incomplete:W.busy));
      else if(!all.length&&!missing){
        var empty=message(W.none);
        noMatch(empty);
        var name=npmPackage(input.word);
        if(window.SF_fbNoMatch&&name)window.SF_fbNoMatch(name.slice(4),empty)
      }
      else if(!all.length){ul.hidden=true;examples.hidden=false}
    }
    function collect(key){
      var request=load(key);
      request.then(function(rows){
        if(rows===null){missing=true;return}
        if(key==='agents')agents=matches(rows,input,true);
        else tools=matches(rows,input,false)
      }).catch(function(){
        if(indexes[key]===request)delete indexes[key];
        listError=true
      }).then(draw)
    }
    collect('servers');collect('agents')
  }

  function copy(s,b){var my=seq;function done(){if(my!==seq)return;b.textContent=W.copied;setTimeout(function(){b.textContent=W.copy},1800)}
    function old(){if(my!==seq)return;var t=el('textarea'),ok=false;t.value=s;t.setAttribute('readonly','');t.style.position='fixed';t.style.opacity='0';document.body.appendChild(t);t.select();try{ok=document.execCommand('copy')}catch(e){}t.remove();if(my!==seq)return;if(ok){done();return}  // an answer that was replaced meanwhile is left alone

      var m=out.querySelector('.vman')||out.appendChild(el('textarea','vman'));m.value=s;m.readOnly=true;m.setAttribute('aria-label',W.cfail);b.textContent=W.cfail;m.focus();m.select()}  // not copied: the text is shown, selected, to copy by hand
    if(navigator.clipboard)navigator.clipboard.writeText(s).then(done,old);else old()}
  function render(d){var lv=LEVELS.test(d.verdict_level)?d.verdict_level:'none',v=typeof d.verdict==='string'&&d.verdict?d.verdict:W.err,
      name=typeof d.name==='string'?d.name:'',page=typeof d.page==='string'&&/^https:\/\/synthfide\.com\//.test(d.page)?d.page:'';
    out.className='verdict '+lv;out.textContent='';out.appendChild(el('p','vt',v));
    if(name)out.appendChild(el('p','vn',name));
    if(lv==='pick'&&Array.isArray(d.candidates)){var c=el('div','vc');
      d.candidates.slice(0,3).forEach(function(x){if(!x||typeof x.name!=='string')return;var s=SF_short([x.name,typeof x.title==='string'?x.title:'']),b=el('button');b.type='button';
        b.appendChild(el('b',null,s));b.appendChild(el('small',null,x.name));b.addEventListener('click',function(){choose(s,x.name)});c.appendChild(b)});
      out.appendChild(c)}
    var row=el('div','va');
    if(page){var a=el('a',null,W.why+' →');a.href=page;row.appendChild(a)}
    if(lv!=='pick'){var b=el('button','vcopy',W.copy);b.type='button';b.addEventListener('click',function(){copy(W.src+v+(name?W.o+name+W.c:'')+(page?W.more+page:''),b)});row.appendChild(b)}
    if(lv==='none')noMatch(row);
    if(row.firstChild)out.appendChild(row)}
  function check(t){
    var my=++seq;hide();out.hidden=false;out.className='verdict wait';out.textContent='';out.appendChild(el('p','vt',W.busy));
    fetch('https://mcp.synthfide.com/check',{method:'POST',headers:{'content-type':'text/plain'},body:JSON.stringify({target:t,lang:lang,intent:'verify'})})
      .then(function(r){if(!r.ok)throw 0;return r.json()})
      .then(function(d){
        if(t.startsWith('https://github.com/')&&d&&d.matched_by&&d.matched_by!=='GitHub repository'){
          d={verdict_level:'none',verdict:W.none}
        }
        if(my===seq)render(d&&typeof d==='object'?d:{})},function(){if(my!==seq)return;out.className='verdict none';out.textContent='';out.appendChild(el('p','vt',W.err))})}

  function agentCheck(query){
    var my=++seq;
    hide();
    out.hidden=false;out.className='verdict wait';out.textContent=W.busy;
    fetch('https://mcp.synthfide.com/agent?agent='+encodeURIComponent(query.value)+'&lang='+lang)
      .then(function(r){if(!r.ok)throw Error();return r.json()})
      .then(function(d){
        if(my!==seq)return;
        var id=d.agent&&d.agent.id;
        if(typeof id==='string'&&/^[a-z0-9.-]+(?:\/[\w.~_-]+)*$/i.test(id)&&!/(^|\/)\.\.?(\/|$)/.test(id)){
          location.assign(root+'agents/a/'+id+'/');
          return
        }
        if(d.agent!==null)throw Error();
        out.className='verdict none';out.textContent='';
        out.appendChild(el('p','vt',query.card?W.card:W.none));
        noMatch(out,query.card?query.value:null)
      }).catch(function(){if(my===seq)out.textContent=W.err})
  }

  function choose(shown,name){
    var query=queryFor(classify(name),'tool');
    if(!query){message(W.package);return}
    selected={shown:shown,query:query};q.value=shown;examples.hidden=true;send(query)
  }
  function changed(e){
    var value=q.value.trim();
    if(asked&&(selected?selected.shown===value:asked.value===value))return;
    selected=null;
    hide();
    examples.hidden=!!value;
    if(asked!==null){seq++;asked=null;out.hidden=true;out.textContent=''}
    if(!composing&&!e.isComposing)tm=setTimeout(function(){search(false)},120)
  }
  q.addEventListener('compositionstart',function(){composing=true;hide()});
  q.addEventListener('compositionend',function(){composing=false;changed({})});
  // Single-line inputs silently join lines. Keep the boundary as a tab so only outer whitespace trims away.
  function singleLine(text){return text.replace(/\r\n?|\n/g,'\t')}
  q.addEventListener('paste',function(e){
    var text=e.clipboardData&&e.clipboardData.getData('text/plain');
    if(!text||!/[\r\n]/.test(text))return;
    e.preventDefault();
    q.setRangeText(singleLine(text),q.selectionStart,q.selectionEnd,'end');
    changed(e)
  });
  q.addEventListener('input',changed);
  f.addEventListener('submit',function(e){
    e.preventDefault();
    if(!composing&&!e.isComposing)search(true)
  });
  f.querySelectorAll('.qtry a[data-n]').forEach(function(a){
    a.addEventListener('click',function(e){
      if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||e.button)return;
      e.preventDefault();
      choose(a.dataset.n.startsWith('npx ')?a.dataset.n:a.textContent,a.dataset.n)
    })
  });
  // A link can prefill the box. Only user interaction starts loading lists.
  var params=new URLSearchParams(location.search),pre=params.get('q');
  if(params.has('q')){
    params.delete('q');
    try{history.replaceState(history.state,'',location.pathname+(params.size?'?'+params:'')+location.hash)}catch(err){}
  }
  if(pre&&(!legacy||!q.value)){
    var initial=singleLine(pre.slice(0,4097)).trim(), parsed=classify(initial);
    q.value=(parsed.both?parsed.agent:parsed.tool)||parsed.agent||parsed.confirm||(parsed.word?initial:'');
    examples.hidden=true;message(parsed.error||W.enter)
  }
  if(legacy&&q.value&&!pre)search(false);
  // Consume only canonical targets. Older values with arguments or labels are ignored.
  var stateKey='sf-home-query';
  document.querySelectorAll('.lang a[hreflang]').forEach(function(a){
    a.addEventListener('click',function(e){
      if(composing||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||e.button)return;
      var text=q.value.trim(),input=classify(text);
      var query=selected&&selected.shown===text?selected.query:queryFor(input,asked?.kind);
      if(!query||input.error||input.confirm)return;
      var checked=asked?.value===query.value&&asked.kind===query.kind;
      try{sessionStorage.setItem(stateKey,JSON.stringify({value:query.value,kind:query.kind,
        checked:checked,time:Date.now()}))}catch(err){}
    })
  });
  try{
    var stored=sessionStorage.getItem(stateKey);
    sessionStorage.removeItem(stateKey);
    var state=JSON.parse(stored);
    if(!pre&&state&&Date.now()-state.time<30000&&typeof state.value==='string'){
      var restored=classify(state.value),query=queryFor(restored,state.kind);
      if(query&&query.value===state.value&&query.kind===state.kind&&!restored.confirm){
        q.value=query.value;examples.hidden=true;
        if(state.checked===true)send(query);
        else message(W.enter)
      }
    }
  }catch(err){}
  q.addEventListener('keydown',function(e){if(e.key==='Escape')hide()});
  q.dataset.searchReady='1'
})();
