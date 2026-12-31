"""Rolling observations of public Registry entries, independent of scores."""

from collections import defaultdict
from datetime import date, timedelta
import re
from urllib.parse import urlsplit

import lookup
import score as S
import tool_list as TL

RETENTION_DAYS = 90

FIELDS = {
    "npm": ("npm package", "npm 包名"),
    "pypi": ("PyPI package", "PyPI 包名"),
    "oci": ("Container image", "镜像名"),
    "package": ("Other packages", "其他安装包"),
    "registry": ("Package source", "安装包来源"),
    "remotes": ("Remote address", "远程地址"),
    "transport": ("Connection method", "连接方式"),
    "repository": ("Repository address", "仓库地址"),
    "owner": ("Repository owner", "仓库所有者"),
    "namespace": ("Registry publisher", "Registry 发布方"),
    "tools": ("Listed tools", "工具清单"),
    "parameters": ("Tool parameters", "工具参数"),
    "readOnlyHint": ("Marked as read-only", "标注为只读"),
    "destructiveHint": ("Marked as able to delete or overwrite", "标注为可能删除或覆盖"),
}

INPUT_LABELS = {
    "path": ("path", "路径"),
    "url": ("URL", "网址"),
    "command": ("command", "命令"),
    "code": ("code", "代码"),
}


def address(raw, repo=False):
    if not isinstance(raw, str) or not raw.strip():
        return None
    url = raw.strip().rstrip("/")
    # Apply the existing publication rule before normalizing case, including for mixed-case secrets.
    safe = (S.R.hide_link if repo else S.R.hide)(url)
    if safe != url or S.R.HIDDEN_RE.match(url):
        return safe
    parts = urlsplit(url)
    host = parts.netloc.lower().removesuffix(":443" if parts.scheme == "https" else ":80")
    path = parts.path
    if repo:
        if host in ("github.com", "www.github.com") and path.count("/") == 2:
            path = path.lower()
        path = path.removesuffix(".git")
    return parts._replace(netloc=host, path=path).geturl()


def observe(entry, sig, state):
    s = entry["server"]
    name = s["name"]
    rec = {"namespace": name.partition("/")[0].lower()}
    packages, sources = defaultdict(set), defaultdict(list)
    for p in s.get("packages") or []:
        kind = str(p.get("registryType")).lower()
        if not isinstance(p.get("identifier"), str):
            continue
        ident = p["identifier"].strip().rstrip("/")
        if kind in ("npm", "pypi", "oci"):
            key = lookup.norm(kind, ident)
            if not key:
                continue
            ident = key.split(":", 1)[1]
            packages[kind].add(ident)
        elif kind == "mcpb" and ident:
            ident = address(ident)
            packages["package"].add(f"{kind} {ident}")
        elif kind in ("nuget", "cargo") and re.fullmatch(r"[\w.-]+", ident, re.ASCII):
            ident = ident.lower()
            packages["package"].add(f"{kind} {ident}")
        else:
            continue
        base = address(p.get("registryBaseUrl"))
        # Each blank source can later acquire its own address, even for the same package.
        sources[f"{kind} {base}" if base else kind].append(ident)
    rec.update({k: sorted(v) for k, v in packages.items()})
    rec["sources"] = {k: sorted(v) for k, v in sources.items()}

    gh = (sig or {}).get("github") or {}
    if gh and sig.get("entry_fp") and sig["entry_fp"] != S.entry_fingerprint(entry):
        gh = {}
    repo = address((s.get("repository") or {}).get("url"), True)
    rec["declared_repository"] = repo
    if not repo and gh.get("via") and gh.get("owner") and gh.get("repo"):
        repo = address(f"https://github.com/{gh['owner']}/{gh['repo']}", True)
    if repo:
        rec["repository"] = repo
    full = gh.get("full_name")
    confirmed = isinstance(full, str) and bool(re.fullmatch(r"[\w.-]+/[\w.-]+", full, re.ASCII))
    owner = full.split("/")[0] if confirmed else gh.get("owner")
    github = lookup.norm("gh", repo) if repo else None
    fallback = github[3:].split("/")[0] if github else None
    if not owner or owner == S.U:
        owner = fallback
    if isinstance(owner, str) and owner != S.U and re.fullmatch(r"[\w.-]+", owner, re.ASCII):
        rec["owner"] = owner.lower()
        if confirmed or (fallback and rec["owner"] != fallback.lower()):
            rec["owner_confirmed"] = True
    if type(gh.get("repo_id")) is int and gh["repo_id"] > 0:
        rec["repo_id"] = gh["repo_id"]
    if isinstance(gh.get("meta_at"), str) and gh["meta_at"]:
        rec["meta_at"] = gh["meta_at"]

    remotes = defaultdict(set)
    for remote in s.get("remotes") or []:
        url = address(remote.get("url"))
        if not url:
            continue
        method = str(remote.get("type")).lower()
        remotes[url].add(method if method in ("streamable-http", "sse") else None)
        e = TL.entry_of(remote, state, name)
        if not e or "hidden" in e or not isinstance(e.get("tools"), list) or not e.get("at"):
            continue
        marks = {}
        for t in e["tools"]:
            key = t.get("name", "")
            if not TL.NAME.fullmatch(key):
                key = "#" + (t.get("long") or S.R.digest(key))
            marks[key] = [t.get("ro"), t.get("de")]
            if "params" in t:
                marks[key].append(t["params"])
        rec.setdefault("lists", {})[url] = {"at": e["at"], "marks": marks}
    if remotes:
        rec["remotes"] = sorted(remotes)
        rec["methods"] = {u: sorted(m - {None}) for u, m in remotes.items()}
    return rec


def visible(rows, entry, state):
    """Respect the tool reader's visibility rules, including on a rebuild between reads."""
    if not any("server_text" in e for e in rows):
        return rows
    s = entry["server"]
    public = set()
    for r in s.get("remotes") or []:
        e = TL.entry_of(r, state, s["name"])
        if e and "hidden" not in e and isinstance(e.get("tools"), list):
            public.add(address(r.get("url")))
    return [e for e in rows if "server_text" not in e or e["via"] in public]


def carry_repository(old, new):
    """A missing scan cannot reverse a confirmed owner or erase a discovered repository."""
    # The original format did not distinguish a package discovery from a declaration.
    declared = new.get("declared_repository")
    if "declared_repository" in old:
        if old["declared_repository"] != declared:
            return
    elif declared and declared != old.get("repository"):
        return
    if "meta_at" in old and "meta_at" in new and new["meta_at"] < old["meta_at"]:
        for field in ("repository", "owner", "owner_confirmed", "repo_id", "meta_at"):
            new.pop(field, None)
            if field in old:
                new[field] = old[field]
        return
    if "repo_id" in old and "repo_id" in new and old["repo_id"] != new["repo_id"]:
        return
    if "repository" in old:
        new.setdefault("repository", old["repository"])
    if old.get("repository") != new.get("repository"):
        return
    for field in ("repo_id", "meta_at"):
        if field in old:
            new.setdefault(field, old[field])
    if "owner" in old and not new.get("owner_confirmed"):
        new["owner"] = old["owner"]
        if old.get("owner_confirmed"):
            new["owner_confirmed"] = True


def grouped(names, key):
    groups = defaultdict(list)
    for name in names:
        groups[key(name)].append(name)
    return groups


def align_legacy_addresses(old, new):
    """Recover path spelling on the first observation after whole-URL lowercasing."""
    old = old.copy()
    repo = new.get("repository")
    if repo and old.get("repository") == repo.lower():
        old["repository"] = repo
    if old.get("remotes"):
        paths = grouped(new.get("remotes", ()), str.lower)
        for url in old["remotes"]:
            paths.setdefault(url, [url])
        old["remotes"] = sorted(path for url in old["remotes"] for path in paths[url])
        # Multiple paths could have shared a single legacy key. Only reuse unambiguous reads.
        for field in ("methods", "lists"):
            if field in old:
                old[field] = {paths[url][0]: value for url, value in old[field].items() if len(paths[url]) == 1}
    return old


def tool_pairs(left, right):
    """Keep exact spellings distinct and pair only unambiguous case changes."""
    before, after = grouped(left, str.lower), grouped(right, str.lower)
    for key in sorted(before.keys() | after.keys()):
        a, b = set(before[key]), set(after[key])
        for name in sorted(a & b):
            yield name, name
        removed, added = a - b, b - a
        if len(removed) == len(added) == 1:
            yield removed.pop(), added.pop()
        else:
            for name in sorted(removed):
                yield name, None
            for name in sorted(added):
                yield None, name


def package_sources(sources):
    """Normalize both saved and current observations, preserving scope-specific registries."""
    result = defaultdict(list)
    for source, names in sources.items():
        kind, _, base = source.partition(" ")
        for name in names:
            if kind == "npm" and not name.startswith("@"):
                registry = kind if base == "https://registry.npmjs.org" else source
            elif kind == "pypi":
                registry = kind if base in ("https://pypi.org", "https://pypi.org/simple") else source
            else:
                registry = source if base else None
            result[kind, name].append(registry)
    return result


def _beyond_blanks(kind, addresses, blanks):
    # Any address could fill a blank. Only the excess count is certain.
    extra = len(addresses) - blanks
    return {f"{kind} ? ×{extra}"} if extra > 0 else set()


def source_changes(before, after):
    """Compare names within each registry, including names shared by multiple registries."""
    if before == after:
        return None
    old, new = package_sources(before), package_sources(after)
    left, right = defaultdict(set), defaultdict(set)
    for package in old.keys() | new.keys():
        kind, name = package
        a, b = old.get(package, ()), new.get(package, ())
        removed, added = set(a).difference(b), set(b).difference(a)
        # Unchanged blanks cannot account for an address appearing or disappearing.
        blanks_filled = a.count(None) - b.count(None)
        if blanks_filled > 0 and added:
            removed.discard(None)
            added = _beyond_blanks(kind, added, blanks_filled)
        elif blanks_filled < 0 and removed:
            added.discard(None)
            removed = _beyond_blanks(kind, removed, -blanks_filled)
        for source in removed:
            left[source or kind].add(name)
        for source in added:
            right[source or kind].add(name)

    lost, gained = [], []
    for source in left.keys() | right.keys():
        removed, added = left[source], right[source]
        kind = source.partition(" ")[0]
        # A package event covers a rename only if every local delta is also a global delta.
        shared = any((kind, n) in new for n in removed) or any((kind, n) in old for n in added)
        if removed and added and not shared:
            continue
        lost.extend((source, n) for n in removed)
        gained.extend((source, n) for n in added)
    if not lost or not gained:
        # A one-sided change only needs a source event for names still listed elsewhere.
        lost = [(s, n) for s, n in lost if (s.partition(" ")[0], n) in new]
        gained = [(s, n) for s, n in gained if (s.partition(" ")[0], n) in old]
    if lost or gained:
        return [sorted(f"{s} · {n}" for s, n in side) or None for side in (lost, gained)]


def diff(old, new, day):
    events = []

    def add(field, a, b, **extra):
        if a != b:
            events.append({"date": day, "field": field, "from": a, "to": b, **extra})

    # Path case and declared_repository were first recorded in the same format.
    if "declared_repository" not in old:
        old = align_legacy_addresses(old, new)
    carry_repository(old, new)
    if "sources" in old and "sources" in new:
        change = source_changes(old["sources"], new["sources"])
        if change:
            add("registry", *change)
        add("package", old.get("package"), new.get("package"))
    for k in ("npm", "pypi", "oci", "remotes", "repository", "namespace"):
        add(k, old.get(k), new.get(k))
    if old.get("owner") and new.get("owner"):
        add("owner", old["owner"], new["owner"])
    before, after = set(old.get("remotes", [])), set(new.get("remotes", []))
    removed, added = before - after, after - before
    for url in new.get("remotes", []):
        prior = next(iter(removed)) if url in added and len(removed) == len(added) == 1 else url
        if prior in old.get("methods", {}):
            add("transport", old["methods"][prior] or None, new["methods"][url] or None, via=url)
        a, b = old.get("lists", {}).get(prior), new.get("lists", {}).get(url)
        if not a:
            continue
        if not b or b["at"] <= a["at"]:
            new.setdefault("lists", {})[url] = a
            continue
        left, right = a["marks"], b["marks"]
        for was, now in tool_pairs(left, right):
            extra = {"via": url, "server_text": {"tool": now or was}}
            if not was or not now:
                add("tools", bool(was), bool(now), **extra)
            else:
                for i, field in enumerate(("readOnlyHint", "destructiveHint")):
                    add(field, left[was][i], right[now][i], **extra)
                # Older lists have only the two marks. No parameter observation differs from an empty one:
                # the last parameters seen stay, so a change is still noticed once they can be read again.
                if was == now and len(left[was]) > 2 and len(right[now]) == 2:
                    right[now].append(left[was][2])
                    continue
                if was == now and len(left[was]) > 2 and len(right[now]) > 2:
                    prev, cur = left[was][2], right[now][2]
                    flagged = [{"name": n, "kinds": cur[n]} for n in sorted(cur.keys() - prev.keys()) if cur[n]]
                    text = {"tool": now}
                    if flagged:
                        text["flagged"] = flagged
                    add("parameters", sorted(prev), sorted(cur), via=url, server_text=text)
    return events


def repository_key(name, rec):
    local = name.partition("/")[2].lower()
    if local and rec.get("repo_id"):
        return local, rec["repo_id"]
    return None


def move_key(name, rec, *, legacy=False):
    local = name.partition("/")[2].lower()
    if not local:
        return None
    # Both sides need this key when either scan lacks an ID.
    packages = tuple(tuple(rec.get(k, ())) for k in ("npm", "pypi", "oci"))
    repo, urls = rec.get("repository"), rec.get("remotes")
    if repo and any(packages) and urls:
        if legacy:
            repo, urls = repo.lower(), sorted({url.lower() for url in urls})
        return local, repo, packages, tuple(urls)
    return None


def matches(prev, cur, events=()):
    """Reserve known names before matching unique identities across namespaces."""
    missing = prev.keys() - cur.keys()
    fresh = cur.keys() - prev.keys() - set(events)
    for name in cur.keys() & prev.keys():
        yield name, name

    def unique_pairs(key, *, fallback=False):
        if not missing or not fresh:
            return
        before = grouped(missing, lambda n: key(n, prev[n]))
        after = grouped(fresh, lambda n: key(n, cur[n]))
        for identity, names in after.items():
            if identity is None or len(names) != 1 or len(before[identity]) != 1:
                continue
            prior, name = before[identity][0], names[0]
            old_id, new_id = prev[prior].get("repo_id"), cur[name].get("repo_id")
            # Never override a conflict or resolve an ambiguous ID with weaker evidence.
            if old_id and new_id and (old_id != new_id or fallback):
                continue
            missing.remove(prior)
            fresh.remove(name)
            yield prior, name

    yield from unique_pairs(repository_key)
    remaining = len(missing)
    yield from unique_pairs(lambda n, rec: n.lower())
    # A case-only rename can leave a single pair sharing a repository ID and local name.
    if len(missing) < remaining:
        yield from unique_pairs(repository_key)

    # Count competing old and new snapshots together wherever the old format lost case.
    legacy_keys = {move_key(n, prev[n]) for n in missing if "declared_repository" not in prev[n]}

    def evidence(name, rec):
        if legacy_keys:
            folded = move_key(name, rec, legacy=True)
            if folded in legacy_keys:
                return folded
        return move_key(name, rec)

    yield from unique_pairs(evidence, fallback=True)


def recent(doc, day, days=30):
    cutoff = (date.fromisoformat(day) - timedelta(days=days)).isoformat()
    return {
        n: kept for n, rows in doc.get("events", {}).items() if (kept := [e for e in rows if cutoff < e["date"] <= day])
    }


def advance(doc, reg, sig, tools, day):
    if (doc.get("date") or "") > day:  # an earlier day would drop everything recorded since
        raise ValueError(f"changes are already recorded up to {doc['date']}: {day} cannot be added")
    cutoff = (date.fromisoformat(day) - timedelta(days=RETENTION_DAYS)).isoformat()
    prev = {}
    for name, rec in doc.get("servers", {}).items():
        seen = rec.get("last_seen", doc.get("date"))
        if seen and cutoff < seen <= day:
            prev[name] = rec if "last_seen" in rec else dict(rec, last_seen=seen)
    cur = {
        e["server"]["name"]: observe(e, sig.get(e["server"]["name"]), tools)
        for e in reg
        if S.LISTING not in (e.get("_meta") or {})
    }
    events = recent(doc, day, RETENTION_DAYS)
    moves = [m for m in doc.get("moves", []) if cutoff < m["date"] <= day]
    for prior, name in matches(prev, cur, events):
        rows = diff(prev[prior], cur[name], day) + events.pop(prior, [])
        if prior != name:
            moves.append({"date": day, "from": prior, "to": name})
            del prev[prior]
        if rows:
            events[name] = rows
    for rec in cur.values():
        rec["last_seen"] = day
    result = {"date": day, "servers": {**prev, **cur}, "events": events}
    if moves:
        result["moves"] = moves
    return result
