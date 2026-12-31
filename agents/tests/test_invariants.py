"""Pre-launch gate 4: the rules nobody wrote down, each stated and proved by exhaustive or randomized tests.
Every rule is listed in tests/INVARIANTS.md with the test that proves it."""

import itertools, json, os, random, re, shutil, sys, tempfile, unittest
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(1, os.path.join(HERE, "..", "..", "mcp-score"))
sys.path.insert(2, HERE)
import agent_card as A  # noqa: E402
import agent_score as S  # noqa: E402
import agent_history as AH  # noqa: E402
import agent_build as B  # noqa: E402
from test_agents import signals, v1_card, other, CARD  # noqa: E402

CHARS = list("abcAZ09-._~/!$&'()*+,;=:@ %?#\\\t") + [
    "%2F",
    "%2e",
    "%41",
    "%7e",
    "%2B",
    "%20",
    "%FF",
    "%zz",
    "..",
    "./",
    "é",
    "😀",
    "例",
    ".json",
    "/.well-known/agent-card.json",
    "/.well-known/agent.json",
]


def random_urls(n, seed=8):
    rnd = random.Random(seed)
    hosts = [
        "x.com",
        "X.COM",
        "a.b.example.org",
        "x.com.",
        "xn--fsqu00a.com",
        "例子.com",
        "%78.com",
        "127.0.0.1",
        "localhost",
        "x.com:443",
        "x.com:8443",
        "u:p@x.com",
    ]
    out = set()
    while len(out) < n:
        path = "".join(rnd.choice(CHARS) for _ in range(rnd.randint(0, 6)))
        if rnd.random() < 0.5:
            path += ".json"
        out.add(
            rnd.choice(["https://", "https://", "HTTPS://", "http://"])
            + rnd.choice(hosts)
            + ("/" if rnd.random() < 0.8 else "")
            + path
        )
    return sorted(out)


class Ids(unittest.TestCase):
    URLS = random_urls(3000)

    def test_random_vectors_file_is_current(self):
        """The 3,000 random cases the TypeScript side checks against (mcp-server/test/agents.test.ts)."""
        want = [[u, A.agent_id(u)] for u in self.URLS]
        path = os.path.join(HERE, "id_random.json")
        if os.environ.get("WRITE_VECTORS"):
            json.dump(want, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        self.assertEqual(json.load(open(path, encoding="utf-8")), want)

    def test_canonical_path_is_idempotent(self):
        for u in self.URLS:
            c = A.card_path(u)
            if c:
                self.assertEqual(A.canon_path(c[1]), c[1], u)

    def test_ids_are_safe_and_name_one_card(self):
        """Every id passes the build's path guard, and two URLs share an id only when they name the same card
        (same host and canonical path) or are the host's own aliases (root and the two well-known paths)."""
        seen = {}
        for u in self.URLS:
            i = A.agent_id(u)
            if not i:
                continue
            self.assertIsNotNone(B.ID_RE.match(i), (u, i))
            host, raw = A.card_path(u)
            key = (host, "") if raw in ("", "/") or raw in A.WELL_KNOWN else (host, raw)
            seen.setdefault(i, set()).add(key)
        for i, keys in seen.items():
            self.assertEqual(len(keys), 1, (i, keys))

    def test_one_profile_per_id_whatever_the_order(self):
        rnd = random.Random(3)
        sigs = {u: signals(v1_card(), url=u, id=None) for u in self.URLS if A.agent_id(u)}
        base = {i: s["url"] for i, s in A.by_id(sigs).items()}
        for _ in range(5):
            items = list(sigs.items())
            rnd.shuffle(items)
            self.assertEqual({i: s["url"] for i, s in A.by_id(dict(items)).items()}, base)


class Scores(unittest.TestCase):
    def test_every_status_combination(self):
        """All 3^11 x 4 status combinations: score is None or an integer 0-100; it is published only at 80%
        coverage; 100 only when every applicable check passed; it is exactly the MCP score's formula; and an
        unknown check never scores lower than the same check failed."""
        keys = list(S.POINTS)
        opts = {k: ([S.PASS, S.FAIL, S.U, S.NA] if k == "provider_site" else [S.PASS, S.FAIL, S.U]) for k in keys}
        n = 0
        for combo in itertools.product(*(opts[k] for k in keys)):
            st = dict(zip(keys, combo))
            score, cov, app = S.tally(st)
            # the reference works from the raw statuses alone, not from anything tally returns
            total = sum(S.POINTS[k] for k in keys if st[k] != S.NA)
            done = sum(S.POINTS[k] for k in keys if st[k] in (S.PASS, S.FAIL))
            earned = sum(S.POINTS[k] for k in keys if st[k] == S.PASS)
            ref = (
                None
                if not done or done < 0.8 * total
                else min(round(Fraction(100 * earned, done)), 99 if done < total else 100)
            )  # exact, halves to even like the MCP score
            self.assertEqual(score, ref, st)
            self.assertAlmostEqual(cov, done / total, msg=st)
            if score is not None:
                self.assertTrue(isinstance(score, int) and 0 <= score <= 100)
                self.assertEqual(score == 100, all(st[k] == S.PASS for k in app), st)
            n += 1
        self.assertEqual(n, 3**11 * 4)

    def test_unknown_is_never_worse_than_failed(self):
        rnd = random.Random(5)
        keys = list(S.POINTS)
        for _ in range(20000):
            st = {k: rnd.choice([S.PASS, S.FAIL, S.U]) for k in keys}
            k = rnd.choice(keys)
            a, _, _ = S.tally(dict(st, **{k: S.U}))
            b, _, _ = S.tally(dict(st, **{k: S.FAIL}))
            if a is not None and b is not None:
                self.assertGreaterEqual(a, b, (st, k))


class History(unittest.TestCase):
    def test_random_histories_stay_consistent(self):
        """Random 12-day histories (payee changes, unknown days, removals, comebacks, another card URL):
        the chain always verifies, no change event involves an unknown value, every change is real, and a
        day never written twice."""
        pay = lambda i: {"agents": [CARD], "payees": [{"network": "eip155:1", "address": "0x%040x" % i}]}  # noqa: E731
        for seed in range(25):
            rnd = random.Random(seed)
            d = tempfile.mkdtemp()
            try:
                for day in range(1, 13):
                    date = f"2026-12-{day:02d}"
                    op = rnd.choice(["same", "pay", "unknown", "gone", "url", "name"])
                    s = {"o": other()}
                    if op != "gone":
                        kw = {"attempted_at": date + "T01:00:00Z", "checked_at": date + "T01:00:00Z"}
                        claims = {
                            "https://example.com/.well-known/synthfide.json": "unknown"
                            if op == "unknown"
                            else pay(rnd.randint(0, 2))
                        }
                        url = "https://agent.example.com/.well-known/agent.json" if op == "url" else CARD
                        s["h"] = signals(
                            v1_card(name=rnd.choice(["A", "B"]) if op == "name" else "A"), url=url, claims=claims, **kw
                        )
                    AH.update(d, s, date)
                    self.assertEqual(AH.update(d, s, date).get("skipped"), True)
                self.assertEqual(AH.H.verify(d), [])
                for l in open(os.path.join(d, "events.jsonl")):
                    e = json.loads(l)
                    if e["type"].endswith("_changed"):
                        self.assertIsNotNone(e["from"])
                        self.assertIsNotNone(e["to"])
                        self.assertNotEqual(e["from"], e["to"])
            finally:
                shutil.rmtree(d)

    def test_any_edit_to_a_past_day_breaks_the_chain(self):
        d = tempfile.mkdtemp()
        try:
            for day in (1, 2, 3):
                AH.update(d, {"h": signals(v1_card(name=f"N{day}")), "o": other()}, f"2026-12-0{day}")
            for target in ("events.jsonl", "manifest.jsonl", os.path.join("snapshots", "2026-12-02.json.gz")):
                p = os.path.join(d, target)
                orig = open(p, "rb").read()
                if target.endswith(".gz"):
                    import gzip

                    open(p, "wb").write(gzip.compress(gzip.decompress(orig).replace(b"N2", b"N9")))
                else:
                    open(p, "wb").write(orig.replace(b"2026-12-02", b"2026-12-09", 1))
                self.assertTrue(AH.H.verify(d), target)
                open(p, "wb").write(orig)
            self.assertEqual(AH.H.verify(d), [])
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
