/** Only space, tab, CR and LF are trimmed, as in lookup.py (String.trim() also removes U+FEFF and others; str.strip() does not).
 * @param {string} s */
const trimWs = (s) => s.replace(/^[ \t\r\n]+|[ \t\r\n]+$/g, "");
const NPM_NAME = /^(?:@[a-z0-9._~!'()*-]+\/[a-z0-9_~-]|[a-z0-9~])[a-z0-9._~-]*$/; // npm's own rules for a package name
const NPM_ALIAS = /@npm:/i;
const NPM_ARCHIVE = /\.(?:tgz|tar\.gz|tar)$/i;
const NPM_VERSION = /^(?:@[a-z0-9._^~<>=*+-]*)?$/; // a version, range or tag; not a URL, path or git spec
const PYPI_NAME = /^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?$/; // PEP 508 project name
const OCI_NAME = /^[a-z0-9][a-z0-9._-]*(?::[0-9]+)?(?:\/[a-z0-9][a-z0-9._-]*)*$/; // registry host[:port] and path, after tag and digest are removed
const URL_RE =
  /^(?:([a-z][a-z0-9+.-]*):\/\/)?(?:[^@/?#\s]*@)?([a-z0-9.-]+)(?::([0-9]{1,5}))?(\/[^?#\s]*)?(?:[?#]\S*)?$/i;
const PATH_OK = /^[A-Za-z0-9\-._~/%!$&'()*+,;=:@]*$/;
const DOT_SEG = /\/(?:\.|%2e){1,2}(?:\/|$)/i; // /./ and /../ change which path a URL means: such URLs are not read

/** [scheme, host, port, path] for an ASCII http(s) URL, with or without the scheme. No URL library, so lookup.py gives the same answer.
 * @param {string} raw @returns {[string, string, string, string] | undefined} */
function splitUrl(raw) {
  const s = trimWs(raw);
  if (!/^[\x20-\x7e]*$/.test(s) || s.includes("\\")) return undefined; // printable ASCII only, as in lookup.py; // a backslash is a path separator to browsers: http://evil.test\@github.com is evil.test
  const m = URL_RE.exec(s);
  if (!m) return undefined;
  const scheme = (m[1] || "https").toLowerCase(),
    host = m[2].toLowerCase(),
    port = m[3] || "",
    path = m[4] || "";
  if (
    (scheme !== "http" && scheme !== "https") ||
    !host.includes(".") ||
    host.startsWith(".") ||
    host.endsWith(".") ||
    host.includes("..") ||
    !PATH_OK.test(path) ||
    DOT_SEG.test(path)
  )
    return undefined;
  return [scheme, host, port, path];
}

/** Canonical key for one kind of identifier, or undefined.
 * @param {"name"|"npm"|"pypi"|"oci"|"gh"|"url"|"host"} kind
 * @param {string | null | undefined} raw */
function norm(kind, raw) {
  let s = trimWs(raw ?? "");
  if (!s) return undefined;
  switch (kind) {
    case "name":
      return "name:" + s.toLowerCase();
    case "npm": {
      // not \s: see lookup.py
      if (NPM_ALIAS.test(s)) return undefined;
      const m = /^(@[^/@ \t\r\n]+\/[^@ \t\r\n]+|[^@ \t\r\n/][^@ \t\r\n]*)(@.*)?$/s.exec(s.toLowerCase());
      // npm treats an unscoped archive name or an archive after @ as a local file.
      if (m && ((!m[1].startsWith("@") && NPM_ARCHIVE.test(m[1])) || NPM_ARCHIVE.test(m[2] ?? ""))) return undefined;
      return m && NPM_NAME.test(m[1]) && NPM_VERSION.test(m[2] ?? "") ? "npm:" + m[1] : undefined; // a URL, path or git spec (also after @) is not a registry package
    }
    case "pypi": {
      const name = s.split(/[=<>!~[ ;@]/, 1)[0],
        rest = s.slice(name.length);
      if (!PYPI_NAME.test(name) || rest.includes("@") || rest.includes("://")) return undefined; // name @ URL installs from that URL, not from PyPI
      return "pypi:" + name.replace(/[-_.]+/g, "-").toLowerCase();
    }
    case "oci": {
      s = s.toLowerCase().split("@", 1)[0];
      const last = s.slice(s.lastIndexOf("/") + 1);
      if (last.includes(":")) s = s.slice(0, s.length - last.length) + last.split(":", 1)[0];
      for (const p of ["docker.io/library/", "docker.io/", "index.docker.io/library/", "index.docker.io/"])
        if (s.startsWith(p)) {
          const rest = s.slice(p.length),
            first = rest.split("/", 1)[0];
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
        if (u && (u[1] === "github.com" || u[1] === "www.github.com") && !u[2])
          // github.com:8443 is not GitHub
          m = /^\/([a-z0-9][a-z0-9-]*)\/([a-z0-9._-]+?)(?:\.git)?(?:\/.*)?$/s.exec(u[3].toLowerCase());
        else if (!u || !s.includes("://")) m = /^([a-z0-9][a-z0-9-]*)\/([a-z0-9._-]+)$/.exec(low);
      }
      return m ? `gh:${m[1]}/${m[2]}` : undefined;
    }
    case "url":
    case "host": {
      const u = splitUrl(s);
      if (!u) return undefined;
      const [scheme, host, port, path] = u;
      if (kind === "host") return "host:" + (host.startsWith("www.") ? host.slice(4) : host);
      const def = scheme === "https" ? "443" : "80";
      return `url:${scheme === "https" ? "" : scheme + "://"}${host}${port && port !== def ? ":" + port : ""}${path.replace(/\/+$/, "")}`;
    }
  }
}

export { trimWs, splitUrl, norm, NPM_ALIAS };
