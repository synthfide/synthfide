"""Public lookup files for find_tool, rebuilt beside the server pages."""
import json
import re
from bisect import bisect_left
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

import before_install as BI
import claims
import lookup
import tool_list as TL
import trials

RULES = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))


def terms(text):
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text or "")
    text = re.sub(r"\bread[ _-]+only\b", " ", text, flags=re.I)
    out = set(lookup.words(text)) - set(RULES["skip"])
    for phrase, words in RULES["zh"].items():
        if phrase in text:
            out.update(words)
    return sorted(out)


def bucket(key, count):
    return int(lookup.shard(key), 16) % count


def domain(url, psl):
    if not psl or not isinstance(url, str):
        return None
    try:
        address = urlsplit(url)
        host = (address.hostname or "").rstrip(".")
        if address.scheme not in ("http", "https") or not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host):
            return None
    except ValueError:
        return None
    rules, wild, exc = psl
    if host.split(".")[-1] not in rules or host in rules or (host not in exc and host.split(".", 1)[1] in wild):
        return None
    return claims.registrable(host, psl)


def remote_way(raw, name, state, psl, trial):
    url = raw.get("url")
    headers = raw["headers"] if isinstance(raw.get("headers"), list) else []
    required = BI.secrets_of(raw, "remote")["keys"] or any(
        isinstance(h, dict) and h.get("isRequired") is True for h in headers)
    way = {"kind": "remote", "domain": domain(url, psl), "declared_keys": bool(required)}
    fact = TL.fact(raw, state, name)
    if not fact or fact["status"] != "listed":
        return way
    entry = TL.entry_of(raw, state, name)
    shown = {t["name"]: t["marked"] for t in fact["server_text"]["tools"]}
    operations = []
    for tool in entry["tools"]:
        op = tool.get("name")
        if op in shown:
            keys = [k for k in tool.get("params", {}) if TL.PARAM_NAME.fullmatch(k)]
            operations.append({"name": op, "marked": shown[op], "terms": terms(" ".join([op, *keys]))})
    way.update(read_at=entry["at"], marks=fact["marks"], operations=operations)
    # Only a public exercise at this exact address may supply evidence.
    exercise = trials.ALLOWED.get(name)
    if exercise and exercise[0] == url and exercise[1] in shown:
        way["endpoint"] = url
        way["trial"] = trial
    return way


def build(registry, reports, state, psl=None):
    by_name = {r["name"]: r for r in reports}
    postings, servers = defaultdict(set), {}
    for entry in registry:
        server = entry["server"]
        name = server["name"]
        ways = []
        r = by_name.get(name, {})
        for via, kind, raw in sorted(BI.ways(server), key=lambda item: item[1] != "remote"):
            if kind == "remote":
                ways.append(remote_way(raw, name, state, psl, r.get("trial")))
            else:
                ways.append({"kind": "local", "package": via})
        if not ways:
            continue
        words = terms(" ".join(s for s in (name, server.get("title"), server.get("description")) if isinstance(s, str)))
        servers[name] = {"terms": words, "ways": ways, "has_page": name in by_name, "score": r.get("score"),
                         "usage_30d": r.get("usage_30d"), "unconfirmed": r.get("trial_status") == "unconfirmed"}
        for term in words:
            postings[term].add(name)
        for way in ways:
            for op in way.get("operations", []):
                for term in op["terms"]:
                    postings[term].add(name)
    return {term: sorted(names) for term, names in postings.items()}, servers


def validate(words, servers):
    """Every posting must resolve to the current server text or a public operation."""
    if any(names != sorted(set(names)) for names in words.values()):
        raise ValueError("unordered find_tool postings")
    counts = defaultdict(int)
    for name, server in servers.items():
        expected = set(server["terms"])
        for way in server["ways"]:
            if way.get("operations") and (way["kind"] != "remote" or not way.get("read_at")):
                raise ValueError("operations without a public list")
            for op in way.get("operations", []):
                if not TL.NAME.fullmatch(op["name"]):
                    raise ValueError("unexpected operation name")
                expected.update(op["terms"])
        for term in expected:
            counts[term] += 1
            names = words.get(term, ())
            i = bisect_left(names, name)
            if i == len(names) or names[i] != name:
                raise ValueError("missing find_tool posting")
    if counts != {key: len(names) for key, names in words.items()}:
        raise ValueError("extra find_tool posting")


def write(folder, registry, reports, state, psl_path=None):
    psl = claims.load_psl(psl_path) if psl_path and Path(psl_path).is_file() else None
    words, servers = build(registry, reports, state, psl)
    validate(words, servers)
    root = Path(folder) / "find-tool"
    root.mkdir(exist_ok=True, parents=True)

    def save(key, data):
        text = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if len(text.encode()) > 25_000_000:
            raise ValueError("find_tool file too large")
        (root / (key + ".json")).write_text(text, encoding="utf-8")

    # One rules file plus both sets of shards must fit the remote read budget.
    if (RULES["word_shards"] + RULES["server_shards"] + 1 > 45 or
            min(RULES["word_shards"], RULES["server_shards"], RULES["max_servers_per_word"]) < 1):
        raise ValueError("invalid find_tool limits")
    for kind, rows in (("word", words), ("server", servers)):
        count = RULES[kind + "_shards"]
        shards = [{} for _ in range(count)]
        for key, value in rows.items():
            shards[bucket(key, count)][key] = value
        for i, shard in enumerate(shards):
            save(f"{kind}-{i}", shard)
    save("rules", RULES)
