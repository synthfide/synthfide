"""Pre-launch gates, second round: the cases GPT-6.3's review asked for. Signatures for every supported
algorithm against an independent verifier, every odd shape a stored card can have, JCS integer limits, tip
gains, removal on 404 or 410, and a history write stopped at every step."""
import copy, gzip, hashlib, json, os, random, re, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(1, os.path.join(HERE, "..", "..", "mcp-score"))
sys.path.insert(2, HERE)
import agent_card as A  # noqa: E402
import agent_score as S  # noqa: E402
import agent_history as AH  # noqa: E402
import agent_build as B  # noqa: E402
import agent_scan as SC  # noqa: E402
from test_agents import signals, v1_card, other, CARD, REG  # noqa: E402

from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature  # noqa: E402

JKU = "https://example.com/jwks.json"
HASH = {"256": hashes.SHA256, "384": hashes.SHA384, "512": hashes.SHA512}
CURVE = {"ES256": (ec.SECP256R1, 32), "ES384": (ec.SECP384R1, 48), "ES512": (ec.SECP521R1, 66)}
_RSA = {}


def keypair(alg, bits=2048):
    """(private key, public JWK) built here with `cryptography` alone, independent of the code under test."""
    if alg in CURVE:
        curve, size = CURVE[alg]
        k = ec.generate_private_key(curve())
        n = k.public_key().public_numbers()
        return k, {"kty": "EC", "crv": {32: "P-256", 48: "P-384", 66: "P-521"}[size],
                   "x": A.b64e(n.x.to_bytes(size, "big")), "y": A.b64e(n.y.to_bytes(size, "big"))}
    if alg[:2] in ("RS", "PS"):
        if bits not in _RSA:
            _RSA[bits] = rsa.generate_private_key(public_exponent=65537, key_size=bits)
        k = _RSA[bits]
        n = k.public_key().public_numbers()
        return k, {"kty": "RSA", "n": A.b64e(n.n.to_bytes((n.n.bit_length() + 7) // 8, "big")), "e": A.b64e(n.e.to_bytes(3, "big"))}
    k = ed25519.Ed25519PrivateKey.generate()
    from cryptography.hazmat.primitives import serialization as ser
    return k, {"kty": "OKP", "crv": "Ed25519", "x": A.b64e(k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw))}


def raw_sign(alg, key, data):
    if alg in CURVE:
        r, s = decode_dss_signature(key.sign(data, ec.ECDSA(HASH[alg[2:]]())))
        size = CURVE[alg][1]
        return r.to_bytes(size, "big") + s.to_bytes(size, "big")
    if alg.startswith("RS"):
        return key.sign(data, padding.PKCS1v15(), HASH[alg[2:]]())
    if alg.startswith("PS"):
        h = HASH[alg[2:]]()
        return key.sign(data, padding.PSS(mgf=padding.MGF1(h), salt_length=h.digest_size), h)
    return key.sign(data)


def signed(card, alg, key, kid="k1", jku=JKU, payload=None):
    prot = A.b64e(json.dumps({"alg": alg, "kid": kid, "jku": jku}).encode())
    body = {k: v for k, v in card.items() if k != "signatures"}
    pl = payload if payload is not None else A.jcs(A._strip_defaults(body)).encode()
    return dict(card, signatures=[{"protected": prot, "signature": A.b64e(raw_sign(alg, key, (prot + "." + A.b64e(pl)).encode()))}])


def rfc7638(jwk):
    req = {"EC": ("crv", "kty", "x", "y"), "RSA": ("e", "kty", "n"), "OKP": ("crv", "kty", "x")}[jwk["kty"]]
    canon = json.dumps({k: jwk[k] for k in req}, separators=(",", ":"), sort_keys=True).encode()
    return A.b64e(hashlib.sha256(canon).digest())


class SignatureMatrix(unittest.TestCase):
    def check(self, card, jwks, jku=JKU):
        return A.verify(card, "agent.example.com", {jku: jwks}, REG)

    def test_every_algorithm(self):
        """For each of the 11 algorithms: a good signature verifies with the RFC 7638 thumbprint computed
        independently; a changed signature, a changed card, another key, a key from another site, a doubled
        kid and a short RSA key never verify; the card as served and with defaults removed both verify."""
        card = v1_card(capabilities={"streaming": False})
        self.assertEqual(sorted(A.ALGS), sorted(["ES256", "ES384", "ES512", "RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "EdDSA", "Ed25519"]))
        for alg in A.ALGS:
            with self.subTest(alg=alg):
                key, jwk = keypair(alg)
                jwk = dict(jwk, kid="k1")
                good = signed(card, alg, key)
                r = self.check(good, {"keys": [jwk]})
                self.assertEqual((r["status"], r["keys"]), ("verified", [rfc7638(jwk)]))
                body = {k: v for k, v in card.items() if k != "signatures"}
                self.assertEqual(self.check(signed(card, alg, key, payload=A.jcs(body).encode()), {"keys": [jwk]})["status"], "verified")
                s = good["signatures"][0]["signature"]
                flipped = dict(good, signatures=[dict(good["signatures"][0], signature=("A" if s[0] != "A" else "B") + s[1:])])
                self.assertEqual(self.check(flipped, {"keys": [jwk]})["status"], "failed")
                self.assertEqual(self.check(dict(good, name="Other"), {"keys": [jwk]})["status"], "failed")
                _, other_jwk = keypair(alg) if alg[:2] not in ("RS", "PS") else keypair(alg, 3072)
                self.assertEqual(self.check(good, {"keys": [dict(other_jwk, kid="k1")]})["status"], "failed")
                elsewhere = signed(card, alg, key, jku="https://evil.example.org/jwks.json")
                self.assertEqual(self.check(elsewhere, {"keys": [jwk]}, "https://evil.example.org/jwks.json")["status"], "failed")
                self.assertEqual(self.check(good, {"keys": [jwk, dict(other_jwk, kid="k1")]})["status"], "failed")
                self.assertEqual(self.check(good, {"keys": [dict(jwk, alg="ES256" if alg != "ES256" else "ES384")]})["status"], "failed")
                self.assertEqual(self.check(good, "unknown")["status"], "unverifiable")
        key, jwk = keypair("RS256", 1024)
        for alg in ("RS256", "RS384", "RS512", "PS256", "PS384", "PS512"):
            try:
                short = signed(card, alg, key)
            except ValueError:  # PS512 cannot even sign with a 1024-bit key: any signature will do
                short = dict(card, signatures=[{"protected": A.b64e(json.dumps({"alg": alg, "kid": "k1", "jku": JKU}).encode()), "signature": A.b64e(b"x" * 128)}])
            self.assertEqual(self.check(short, {"keys": [dict(jwk, kid="k1")]})["status"], "failed", alg)


class CardShapes(unittest.TestCase):
    def test_any_value_in_any_field_never_stops_a_profile(self):
        """Real dry run, 17 Dec 2026: a card whose provider.organization was an object stopped the whole build.
        Every field of a full card, replaced by each JSON type, still gives a profile, a page and a history
        record, whether or not the scanner would accept the card today (a stored card may be older)."""
        weird = [None, 0, 1.5, True, "", "x", [], [1], ["x"], {}, {"a": 1}, [{"a": 1}], -1, "<b>", 2 ** 60]
        base = v1_card()
        paths = []

        def walk(o, p):
            for k, v in (o.items() if isinstance(o, dict) else enumerate(o) if isinstance(o, list) else []):
                paths.append(p + [k])
                walk(v, p + [k])
        walk(base, [])
        paths += [[k] for k in ("signatures", "url", "additionalInterfaces", "preferredTransport", "protocolVersion", "iconUrl")]
        n = 0
        for path in paths:
            for w in weird:
                c = copy.deepcopy(base)
                o = c
                for k in path[:-1]:
                    o = o[k]
                o[path[-1]] = w
                sig = signals(c)
                p = B.profile(sig, {}, REG, today="2026-12-17")
                json.dumps(p)
                self.assertTrue(p["name"] is None or isinstance(p["name"], str), (path, w))
                self.assertTrue(p["provider"] is None or isinstance(p["provider"], str), (path, w))
                B.agent_page(p, "../")
                B.index_page([p], "../", 1)
                failed = []
                AH.snapshot({sig["url"]: sig}, REG, failed)
                self.assertEqual(failed, [], (path, w))
                n += 1
        self.assertGreater(n, 400)


class Numbers(unittest.TestCase):
    def test_integer_limits(self):
        """rfc8785 takes integers within +-(2**53 - 1); from 2**53 up they are written as the double a
        JavaScript reader sees; an integer beyond any double has no canonical form."""
        self.assertEqual(A.jcs(2 ** 53 - 1), "9007199254740991")
        self.assertEqual(A.jcs(-(2 ** 53 - 1)), "-9007199254740991")
        self.assertEqual(A.jcs(2 ** 53), "9007199254740992")
        self.assertEqual(A.jcs(-(2 ** 53)), "-9007199254740992")
        self.assertEqual(A.jcs(2 ** 53 + 1), "9007199254740992")
        self.assertEqual(A.jcs([10 ** 21]), "[1e+21]")
        for big in (10 ** 400, -(10 ** 400)):
            with self.assertRaises(ValueError):
                A.jcs({"a": big})


class Tips(unittest.TestCase):
    def test_gain_is_the_published_score_change(self):
        """Each tip's gain is exactly the published score after fixing that check alone minus the score now,
        never shown while the score is unpublished (46 of 80 points done = 58; fixing 8 points makes 68: +10)."""
        rnd = random.Random(11)
        keys = list(S.POINTS)
        for _ in range(20000):
            st = {k: rnd.choice([S.PASS, S.FAIL, S.U] + ([S.NA] if k == "provider_site" else [])) for k in keys}
            score, _, _ = S.tally(st)
            for t in S.tips_for(st):
                fixed, _, _ = S.tally(dict(st, **{t["id"]: S.PASS}))
                self.assertEqual(t["gain"], None if score is None else fixed - score, (st, t["id"]))
                if t["gain"] is not None:
                    self.assertTrue(0 <= t["gain"] and score + t["gain"] <= 100)


class Removal(unittest.TestCase):
    def setUp(self):
        self.http = SC.M.http

    def tearDown(self):
        SC.M.http = self.http

    def run_day(self, prev, answer):
        SC.M.http = lambda url, **kw: (404 if answer == 410 else answer, b"")  # noqa: E731  M.http reports 410 as 404
        u, st, card = SC.fetch_card("agent.example.com")
        s = {"status": st, "attempted_at": "2026-12-17T00:00:00Z", "sources": [], "mcp": [], "card": card}
        return SC.merge(prev, s)

    def test_404_or_410_twice_in_a_row_removes_a_card(self):
        for a, b in [(404, 404), (410, 410), (404, 410), (410, 404)]:
            prev = signals(v1_card())
            one = self.run_day(prev, a)
            self.assertTrue(one.get("card"), (a, b))
            self.assertFalse(self.run_day(one, b).get("card"), (a, b))

    def test_a_host_that_does_not_answer_is_asked_once(self):
        calls = []
        SC.M.http = lambda url, **kw: (calls.append((url, kw.get("timeout"))), (0, b""))[1]  # noqa: E731
        self.assertEqual(SC.fetch_card("agent.example.com")[1], 0)
        self.assertEqual(calls, [("https://agent.example.com/.well-known/agent-card.json", SC.CARD_TIMEOUT)])
        prev = signals(v1_card())
        self.assertTrue(self.run_day(self.run_day(prev, 0), 0).get("card"))  # no answer is never a removal

    def test_anything_else_between_resets_the_count(self):
        for mid in (0, 403, 429, 500, 503, 200):
            prev = signals(v1_card())
            one = self.run_day(prev, 404)
            two = self.run_day(one, mid)
            self.assertTrue(two.get("card"), mid)
            self.assertTrue(self.run_day(two, 410).get("card"), mid)


class HttpLayer(unittest.TestCase):
    """Removal decided from real HTTP answers: only 404 or 410 at both card paths, twice in a row."""

    def setUp(self):
        self.saved = (SC.M._opener, SC.M.public_host, SC.M.time.sleep)
        SC.M.public_host = lambda h: True  # noqa: E731
        SC.M.time.sleep = lambda s: None  # noqa: E731

    def tearDown(self):
        SC.M._opener, SC.M.public_host, SC.M.time.sleep = self.saved
        SC.M._cache.clear()

    def answer(self, codes):
        import io, urllib.error

        class Opener:
            def open(self, req, timeout=None):
                c = codes[req.full_url.rsplit("/", 1)[-1]]
                if c == "timeout":
                    raise TimeoutError()
                raise urllib.error.HTTPError(req.full_url, c, "x", {}, io.BytesIO(b""))
        SC.M._opener = Opener()
        SC.M._cache.clear()

    def test_only_404_or_410_count_toward_removal(self):
        table = [((404, 410), True), ((410, 404), True), ((404, 404), True), ((410, 410), True),
                 ((451, 404), False), ((404, 451), False), ((403, 410), False), (("timeout", 404), False),
                 ((429, 404), False), ((404, 503), False), ((500, 500), False)]
        for (a, b), removed in table:
            with self.subTest(codes=(a, b)):
                self.answer({"agent-card.json": a, "agent.json": b})
                st = SC.fetch_card("agent.example.com")[1]
                self.assertEqual(st == 404, removed)
                day = lambda prev: SC.merge(prev, {"status": st, "attempted_at": "2026-12-17T00:00:00Z", "sources": [], "mcp": [], "card": None})  # noqa: E731
                self.assertEqual(not day(day(signals(v1_card()))).get("card"), removed)

    def test_second_path_is_asked_unless_the_host_gave_no_answer(self):
        asked = []
        for first, want in ((503, 2), (451, 2), (403, 2), ("timeout", 1)):
            self.answer({"agent-card.json": first, "agent.json": 404})
            real = SC.M._opener.open
            SC.M._opener.open = lambda req, timeout=None, real=real: (asked.append(req.full_url), real(req, timeout))[1]
            SC.fetch_card("agent.example.com")
            self.assertEqual(len({u for u in asked}), want, first)
            asked.clear()


class Sources(unittest.TestCase):
    def test_a_card_dropped_by_its_source_list_is_still_checked(self):
        d = tempfile.mkdtemp()
        saved = SC.card_signals
        try:
            hosts, out = os.path.join(d, "hosts.json"), os.path.join(d, "agents.json")
            json.dump({}, open(hosts, "w"))
            json.dump({"agent.example.com": dict(signals(v1_card()), target="agent.example.com", sources=["seed"], mcp=[], status=200,
                                                 attempted_at="2026-12-01T00:00:00Z")}, open(out, "w"))
            seen = []
            SC.card_signals = lambda t, info: (seen.append(t), {"target": t, "attempted_at": "2026-12-17T00:00:00Z", "status": 0, "sources": [], "mcp": []})[1]
            SC.collect(hosts, out)
            self.assertEqual(seen, ["agent.example.com"])
            self.assertTrue(json.load(open(out))["agent.example.com"].get("card"))
        finally:
            SC.card_signals = saved
            shutil.rmtree(d)


class Order(unittest.TestCase):
    def test_scan_order_never_changes_the_history(self):
        """The same readings arriving in any order (and one card read through two targets) give
        byte-identical history files and the same chosen record."""
        rnd = random.Random(4)
        recs = [(f"t{i}", signals(v1_card(name=f"N{i}"), host=f"a{i}.example.org", id=None,
                                  url=f"https://a{i}.example.org/.well-known/agent-card.json")) for i in range(6)]
        recs += [("dup1", signals(v1_card(name="Old"), url=CARD, checked_at="2026-12-16T00:00:00Z")),
                 ("dup2", signals(v1_card(name="New"), url=CARD, checked_at="2026-12-17T00:00:00Z"))]
        want = None
        for _ in range(8):
            rnd.shuffle(recs)
            d = tempfile.mkdtemp()
            try:
                AH.update(d, {"o": other()}, "2026-12-16")
                AH.update(d, dict(recs), "2026-12-17")
                got = files(d)
            finally:
                shutil.rmtree(d)
            want = want or got
            self.assertEqual(got, want)
            self.assertEqual(A.by_id(dict(recs))["agent.example.com"]["card"]["name"], "New")


class SiteCopy(unittest.TestCase):
    def test_only_a_complete_build_reaches_the_site(self):
        import site_check
        d = tempfile.mkdtemp()
        try:
            json.dump({"h": signals(v1_card()), "o": other()}, open(os.path.join(d, "s.json"), "w"))
            B.main(os.path.join(d, "s.json"), os.path.join(d, "out"))
            self.assertEqual(site_check.check(os.path.join(d, "out")), [])
            for f in ("agents/api/o.example.org.json", "agents/a/agent.example.com/index.html", "agents/index.html", "agents/api/index.json"):
                p = os.path.join(d, "out", f)
                raw = open(p, "rb").read()
                os.remove(p)
                self.assertNotEqual(site_check.check(os.path.join(d, "out")), [], f)
                open(p, "wb").write(raw)
            open(os.path.join(d, "out", "agents/api/o.example.org.json"), "w").close()
            self.assertNotEqual(site_check.check(os.path.join(d, "out")), [])
        finally:
            shutil.rmtree(d)
        wf = open(os.path.join(HERE, "..", "..", ".github", "workflows", "mcp-score.yml"), encoding="utf-8").read()
        self.assertIn("python agents/site_check.py _agents; then cp -r _agents/agents _site/", wf)
        src = open(os.path.join(HERE, "..", "site_check.py"), encoding="utf-8").read()
        self.assertEqual(re.findall(r"^import (.*)$", src, re.M), ["json, os, re, sys"])  # runs without the agents job's packages


def files(d):
    out = {}
    for root, _, fs in os.walk(d):
        for f in fs:
            p = os.path.join(root, f)
            raw = open(p, "rb").read()
            out[os.path.relpath(p, d)] = gzip.decompress(raw) if f.endswith(".gz") else raw
    return out


class Stop(Exception):
    pass


class Interrupted(unittest.TestCase):
    """A history write stopped at any step, also with a half-written file, is rolled back on the next run,
    which then writes exactly what an uninterrupted run writes. Without the record of an unfinished write,
    nothing is ever rolled back: a finished day that was changed or removed stops the history and the build."""
    STEPS = ["pending", "snapshot", "latest", "events", "manifest", "cleared"]

    def day(self, n, name="A"):
        d = f"2026-12-{n:02d}"
        return {"o": other(), "h": signals(v1_card(name=name), attempted_at=d + "T01:00:00Z", checked_at=d + "T01:00:00Z")}

    def setUp(self):
        self.base = tempfile.mkdtemp()
        for n, name in ((1, "A"), (2, "B"), (3, "B")):
            AH.update(self.base, self.day(n, name), f"2026-12-{n:02d}")
        self.want = self.run_clean(self.base, 4)
        self.empty = tempfile.mkdtemp()
        self.want_first = self.run_clean(self.empty, 1)

    def tearDown(self):
        AH.H._step = lambda name: None  # noqa: E731
        for d in (self.base, self.empty):
            shutil.rmtree(d, ignore_errors=True)

    def copy(self, src):
        d = tempfile.mkdtemp()
        shutil.rmtree(d)
        shutil.copytree(src, d)
        return d

    def run_clean(self, src, n):
        d = self.copy(src)
        try:
            AH.update(d, self.day(n, "C"), f"2026-12-{n:02d}")
            return files(d)
        finally:
            shutil.rmtree(d)

    def stopped(self, src, n, step, tear=None):
        """A copy of src where day n's write stopped right after `step` (and `tear` was half written)."""
        d = self.copy(src)

        def stop(name):
            if name == step:
                raise Stop()
        AH.H._step = stop
        try:
            with self.assertRaises(Stop):
                AH.update(d, self.day(n, "C"), f"2026-12-{n:02d}")
        finally:
            AH.H._step = lambda name: None  # noqa: E731
        if tear:
            p = os.path.join(d, tear)
            raw = open(p, "rb").read()
            open(p, "wb").write(raw[: len(raw) - 7])
        return d

    def test_every_stopping_point_recovers_to_the_same_bytes(self):
        cases = [(s, None) for s in self.STEPS] + [("events", "events.jsonl"), ("manifest", "manifest.jsonl")]
        for src, n, want in ((self.base, 4, self.want), (self.empty, 1, self.want_first)):
            for step, tear in cases:
                with self.subTest(day=n, step=step, tear=tear):
                    d = self.stopped(src, n, step, tear)
                    try:
                        if step != "cleared":
                            self.assertNotEqual(AH.H.verify(d), [])  # an unfinished write never verifies
                            sig = os.path.join(tempfile.mkdtemp(), "sig.json")
                            json.dump(self.day(n, "C"), open(sig, "w"))
                            with self.assertRaises(SystemExit):  # and is never built from
                                B.main(sig, os.path.join(d, "out"), d)
                        AH.update(d, self.day(n, "C"), f"2026-12-{n:02d}")
                        self.assertEqual(AH.H.verify(d), [])
                        self.assertEqual(files(d), want)
                    finally:
                        shutil.rmtree(d)

    def test_a_changed_finished_day_is_never_repaired(self):
        def lines(d, f):
            return open(os.path.join(d, f), "rb").read().splitlines()

        def put(d, f, ls):
            open(os.path.join(d, f), "wb").write(b"\n".join(ls) + b"\n")
        damage = {
            "event changed": lambda d: put(d, "events.jsonl", [lines(d, "events.jsonl")[0][:-1] + b',"x":1}'] + lines(d, "events.jsonl")[1:]),
            "first event broken": lambda d: put(d, "events.jsonl", [lines(d, "events.jsonl")[0][:5]] + lines(d, "events.jsonl")[1:]),
            "last event broken": lambda d: put(d, "events.jsonl", lines(d, "events.jsonl")[:-1] + [lines(d, "events.jsonl")[-1][:5]]),
            "last event removed": lambda d: put(d, "events.jsonl", lines(d, "events.jsonl")[:-1]),
            "snapshot changed": lambda d: AH.H._write_gz(os.path.join(d, "snapshots", "2026-12-02.json.gz"),
                                                         gzip.decompress(open(os.path.join(d, "snapshots", "2026-12-02.json.gz"), "rb").read()).replace(b'"B"', b'"Z"')),
            "first manifest line broken": lambda d: put(d, "manifest.jsonl", [lines(d, "manifest.jsonl")[0][:10]] + lines(d, "manifest.jsonl")[1:]),
            "last manifest line broken": lambda d: put(d, "manifest.jsonl", lines(d, "manifest.jsonl")[:-1] + [lines(d, "manifest.jsonl")[-1][:10]]),
            "last finished day removed": lambda d: put(d, "manifest.jsonl", lines(d, "manifest.jsonl")[:-1]),
            "manifest field missing": lambda d: put(d, "manifest.jsonl", [b'{"date": "2026-12-01"}'] + lines(d, "manifest.jsonl")[1:]),
            "manifest removed": lambda d: os.remove(os.path.join(d, "manifest.jsonl")),
            "pending record damaged": lambda d: open(os.path.join(d, "pending.json"), "w").write("{"),
        }
        for what, hurt in damage.items():
            with self.subTest(damage=what):
                d = self.copy(self.base)
                try:
                    hurt(d)
                    before = files(d)
                    with self.assertRaises(SystemExit):
                        AH.update(d, self.day(4, "C"), "2026-12-04")
                    self.assertEqual(files(d), before)
                    sig = os.path.join(d, "sig.json")
                    json.dump(self.day(4, "C"), open(sig, "w"))
                    with self.assertRaises(SystemExit):
                        B.main(sig, os.path.join(d, "out"), d)
                    self.assertFalse(os.path.exists(os.path.join(d, "out")))
                finally:
                    shutil.rmtree(d)

    def test_same_input_same_bytes(self):
        self.assertEqual(self.run_clean(self.base, 4), self.want)


if __name__ == "__main__":
    unittest.main()
