"""Pre-launch gates, second round. Signatures for every supported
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
from test_agents import signals, v1_card, other, gone, CARD, REG  # noqa: E402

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
        return k, {
            "kty": "EC",
            "crv": {32: "P-256", 48: "P-384", 66: "P-521"}[size],
            "x": A.b64e(n.x.to_bytes(size, "big")),
            "y": A.b64e(n.y.to_bytes(size, "big")),
        }
    if alg[:2] in ("RS", "PS"):
        if bits not in _RSA:
            _RSA[bits] = rsa.generate_private_key(public_exponent=65537, key_size=bits)
        k = _RSA[bits]
        n = k.public_key().public_numbers()
        return k, {
            "kty": "RSA",
            "n": A.b64e(n.n.to_bytes((n.n.bit_length() + 7) // 8, "big")),
            "e": A.b64e(n.e.to_bytes(3, "big")),
        }
    k = ed25519.Ed25519PrivateKey.generate()
    from cryptography.hazmat.primitives import serialization as ser

    return k, {
        "kty": "OKP",
        "crv": "Ed25519",
        "x": A.b64e(k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)),
    }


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
    return dict(
        card,
        signatures=[{"protected": prot, "signature": A.b64e(raw_sign(alg, key, (prot + "." + A.b64e(pl)).encode()))}],
    )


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
        self.assertEqual(
            sorted(A.ALGS),
            sorted(
                ["ES256", "ES384", "ES512", "RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "EdDSA", "Ed25519"]
            ),
        )
        for alg in A.ALGS:
            with self.subTest(alg=alg):
                key, jwk = keypair(alg)
                jwk = dict(jwk, kid="k1")
                good = signed(card, alg, key)
                r = self.check(good, {"keys": [jwk]})
                self.assertEqual((r["status"], r["keys"]), ("verified", [rfc7638(jwk)]))
                body = {k: v for k, v in card.items() if k != "signatures"}
                self.assertEqual(
                    self.check(signed(card, alg, key, payload=A.jcs(body).encode()), {"keys": [jwk]})["status"],
                    "verified",
                )
                s = good["signatures"][0]["signature"]
                flipped = dict(
                    good, signatures=[dict(good["signatures"][0], signature=("A" if s[0] != "A" else "B") + s[1:])]
                )
                self.assertEqual(self.check(flipped, {"keys": [jwk]})["status"], "failed")
                self.assertEqual(self.check(dict(good, name="Other"), {"keys": [jwk]})["status"], "failed")
                _, other_jwk = keypair(alg) if alg[:2] not in ("RS", "PS") else keypair(alg, 3072)
                self.assertEqual(self.check(good, {"keys": [dict(other_jwk, kid="k1")]})["status"], "failed")
                elsewhere = signed(card, alg, key, jku="https://evil.example.org/jwks.json")
                self.assertEqual(
                    self.check(elsewhere, {"keys": [jwk]}, "https://evil.example.org/jwks.json")["status"], "failed"
                )
                self.assertEqual(self.check(good, {"keys": [jwk, dict(other_jwk, kid="k1")]})["status"], "failed")
                self.assertEqual(
                    self.check(good, {"keys": [dict(jwk, alg="ES256" if alg != "ES256" else "ES384")]})["status"],
                    "failed",
                )
                self.assertEqual(self.check(good, "unknown")["status"], "unverifiable")
        key, jwk = keypair("RS256", 1024)
        for alg in ("RS256", "RS384", "RS512", "PS256", "PS384", "PS512"):
            try:
                short = signed(card, alg, key)
            except ValueError:  # PS512 cannot even sign with a 1024-bit key: any signature will do
                short = dict(
                    card,
                    signatures=[
                        {
                            "protected": A.b64e(json.dumps({"alg": alg, "kid": "k1", "jku": JKU}).encode()),
                            "signature": A.b64e(b"x" * 128),
                        }
                    ],
                )
            self.assertEqual(self.check(short, {"keys": [dict(jwk, kid="k1")]})["status"], "failed", alg)


class CardShapes(unittest.TestCase):
    def test_any_value_in_any_field_never_stops_a_profile(self):
        """Real dry run, 17 Dec 2026: a card whose provider.organization was an object stopped the whole build.
        Every field of a full card, replaced by each JSON type, still gives a profile, a page and a history
        record, whether or not the scanner would accept the card today (a stored card may be older)."""
        weird = [None, 0, 1.5, True, "", "x", [], [1], ["x"], {}, {"a": 1}, [{"a": 1}], -1, "<b>", 2**60]
        base = v1_card()
        paths = []

        def walk(o, p):
            for k, v in o.items() if isinstance(o, dict) else enumerate(o) if isinstance(o, list) else []:
                paths.append(p + [k])
                walk(v, p + [k])

        walk(base, [])
        paths += [
            [k]
            for k in ("signatures", "url", "additionalInterfaces", "preferredTransport", "protocolVersion", "iconUrl")
        ]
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
        self.assertEqual(A.jcs(2**53 - 1), "9007199254740991")
        self.assertEqual(A.jcs(-(2**53 - 1)), "-9007199254740991")
        self.assertEqual(A.jcs(2**53), "9007199254740992")
        self.assertEqual(A.jcs(-(2**53)), "-9007199254740992")
        self.assertEqual(A.jcs(2**53 + 1), "9007199254740992")
        self.assertEqual(A.jcs([10**21]), "[1e+21]")
        for big in (10**400, -(10**400)):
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

        calls = {}

        class Body:
            def __init__(self, status, data):
                self.status, self.data = status, data

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n=None):
                if self.data is None:
                    raise TimeoutError()  # headers came, the body did not
                return self.data

        class Opener:
            def open(self, req, timeout=None):
                name = req.full_url.rsplit("/", 1)[-1]
                seq = codes[name] if isinstance(codes[name], list) else [codes[name]]
                c = seq[min(calls.setdefault(name, 0), len(seq) - 1)]
                calls[name] += 1
                if c == "timeout":
                    raise TimeoutError()
                if c == "cut":
                    return Body(200, None)
                if c == 200:
                    return Body(200, json.dumps(v1_card()).encode())
                raise urllib.error.HTTPError(req.full_url, c, "x", {}, io.BytesIO(b""))

        SC.M._opener = Opener()
        SC.M._cache.clear()

    def test_only_404_or_410_count_toward_removal(self):
        table = [
            ((404, 410), True),
            ((410, 404), True),
            ((404, 404), True),
            ((410, 410), True),
            ((451, 404), False),
            ((404, 451), False),
            ((403, 410), False),
            (("timeout", 404), False),
            ((429, 404), False),
            ((404, 503), False),
            ((500, 500), False),
        ]
        for (a, b), removed in table:
            with self.subTest(codes=(a, b)):
                self.answer({"agent-card.json": a, "agent.json": b})
                st = SC.fetch_card("agent.example.com")[1]
                self.assertEqual(st == 404, removed)
                day = lambda prev: SC.merge(
                    prev, {"status": st, "attempted_at": "2026-12-17T00:00:00Z", "sources": [], "mcp": [], "card": None}
                )  # noqa: E731
                self.assertEqual(not day(day(signals(v1_card()))).get("card"), removed)

    def test_an_answer_cut_off_or_a_retry_that_times_out_is_not_silence(self):
        for first in ("cut", [503, "timeout"], [429, "timeout"]):
            with self.subTest(first=first):
                self.answer({"agent-card.json": first, "agent.json": 200})
                url, st, card = SC.fetch_card("agent.example.com")
                self.assertEqual((url, st), ("https://agent.example.com/.well-known/agent.json", 200))

    def test_the_mcp_score_reads_451_as_unknown_and_404_410_as_absent(self):
        for code, want in ((451, 0), (404, 404), (410, 404), (403, 0), (503, 0), ("timeout", 0), ("cut", 0)):
            self.answer({"x.json": code})
            self.assertEqual(
                SC.M.http("https://example.com/x.json")[0], want, code
            )  # raw=False, as the MCP scan calls it
            self.assertEqual(SC.M.get_json("https://example.com/x.json"), None if want == 404 else SC.M.UNKNOWN, code)

    def test_second_path_is_asked_unless_the_host_gave_no_answer(self):
        asked = []
        for first, want in ((503, 2), (451, 2), (403, 2), ("timeout", 1)):
            self.answer({"agent-card.json": first, "agent.json": 404})
            real = SC.M._opener.open
            SC.M._opener.open = lambda req, timeout=None, real=real: (asked.append(req.full_url), real(req, timeout))[1]
            SC.fetch_card("agent.example.com")
            self.assertEqual(len({u for u in asked}), want, first)
            asked.clear()


class ShortRead(unittest.TestCase):
    """A real HTTP response that announces 1000 bytes and ends after 20 returns those 20 bytes without an
    error: that is an answer cut off (599), never a 200 whose body could be read as a card."""

    def setUp(self):
        self.saved = (SC.M._opener, SC.M.public_host, SC.M.time.sleep)
        SC.M.public_host = lambda h: True  # noqa: E731
        SC.M.time.sleep = lambda s: None  # noqa: E731

    def tearDown(self):
        SC.M._opener, SC.M.public_host, SC.M.time.sleep = self.saved
        SC.M._cache.clear()

    def serve(self, head, body):
        import http.client, io

        class Sock:
            def makefile(self, mode, *a, **kw):
                return io.BytesIO(head + body)

        class Opener:
            def open(self, req, timeout=None):
                r = http.client.HTTPResponse(Sock(), method=req.get_method())
                r.begin()
                return r

        SC.M._opener = Opener()

    def test_a_short_body_without_an_error_is_cut_off(self):
        card = json.dumps(v1_card()).encode()
        self.serve(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % (len(card) + 500), card)
        self.assertEqual(SC.M.http("https://a.example.org/x", raw=True), (599, b""))
        SC.M._cache.clear()
        self.assertEqual(SC.M.http("https://a.example.org/x"), (0, b""))
        SC.M._cache.clear()
        self.serve(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(card), card)
        self.assertEqual(SC.M.http("https://a.example.org/x", raw=True), (200, card))
        SC.M._cache.clear()
        self.serve(b"HTTP/1.1 200 OK\r\n\r\n", card)  # no length given: the body ends with the connection
        self.assertEqual(SC.M.http("https://a.example.org/x", raw=True), (200, card))
        SC.M._cache.clear()
        self.serve(b"HTTP/1.1 200 OK\r\nContent-Length: 50\r\n\r\n", b"x" * 50)  # stopped by our own limit
        self.assertEqual(SC.M.http("https://a.example.org/x", limit=10, raw=True), (200, b"x" * 10))


class Sources(unittest.TestCase):
    def test_a_card_dropped_by_its_source_list_is_still_checked(self):
        d = tempfile.mkdtemp()
        saved = SC.card_signals
        try:
            hosts, out = os.path.join(d, "hosts.json"), os.path.join(d, "agents.json")
            json.dump({}, open(hosts, "w"))
            json.dump(
                {
                    "agent.example.com": dict(
                        signals(v1_card()),
                        target="agent.example.com",
                        sources=["seed"],
                        mcp=[],
                        status=200,
                        attempted_at="2026-12-01T00:00:00Z",
                    )
                },
                open(out, "w"),
            )
            seen = []
            SC.card_signals = lambda t, info: (
                seen.append(t),
                {"target": t, "attempted_at": "2026-12-17T00:00:00Z", "status": 0, "sources": [], "mcp": []},
            )[1]
            SC.collect(hosts, out)
            self.assertEqual(seen, ["agent.example.com"])
            self.assertTrue(json.load(open(out))["agent.example.com"].get("card"))
        finally:
            SC.card_signals = saved
            shutil.rmtree(d)


class Evidence(unittest.TestCase):
    def test_a_card_is_recorded_removed_only_with_a_reading_that_shows_it_gone(self):
        """Signals lost or a scan cut short leave cards unread: they are kept as they were. Only a target read
        after the card's last reading that found no card twice in a row (or another card) records a removal."""
        urls = {i: f"https://a{i}.example.org/.well-known/agent-card.json" for i in range(4)}
        day1 = {
            f"a{i}.example.org": signals(
                v1_card(name=f"N{i}"),
                host=f"a{i}.example.org",
                target=f"a{i}.example.org",
                id=None,
                url=u,
                attempted_at="2026-12-01T01:00:00Z",
            )
            for i, u in urls.items()
        }
        cases = {
            "signals lost, one card read": (
                {"a0.example.org": dict(day1["a0.example.org"], attempted_at="2026-12-02T01:00:00Z")},
                [],
            ),
            "gone twice in a row": (
                {
                    "a0.example.org": dict(day1["a0.example.org"], attempted_at="2026-12-02T01:00:00Z"),
                    "a1.example.org": gone(urls[1], "2026-12-02T01:00:00Z", "a1.example.org"),
                },
                ["a1.example.org"],
            ),
            "a gone mark older than the card's last reading": (
                {
                    "a0.example.org": dict(day1["a0.example.org"], attempted_at="2026-12-02T01:00:00Z"),
                    "a1.example.org": gone(urls[1], "2026-11-30T01:00:00Z", "a1.example.org"),
                },
                [],
            ),
            "a gone mark for another URL": (
                {
                    "a0.example.org": dict(day1["a0.example.org"], attempted_at="2026-12-02T01:00:00Z"),
                    "a1.example.org": gone("https://a1.example.org/x.json", "2026-12-02T01:00:00Z", "a1.example.org"),
                },
                [],
            ),
        }
        for what, (day2, want) in cases.items():
            with self.subTest(what):
                d = tempfile.mkdtemp()
                try:
                    AH.update(d, day1, "2026-12-01")
                    AH.update(d, day2, "2026-12-02")
                    ev = [json.loads(l) for l in open(os.path.join(d, "events.jsonl"))]
                    self.assertEqual(sorted(e["agent"] for e in ev if e["type"] == "card_removed"), want)
                    latest = AH.H._read_gz(os.path.join(d, "latest.json.gz"))
                    self.assertEqual(sorted(latest), sorted(set(f"a{i}.example.org" for i in range(4)) - set(want)))
                finally:
                    shutil.rmtree(d)

    def test_an_old_cache_never_joins_two_separate_misses(self):
        """200, then 404, then 200 recorded in the history, then an old cache from the first 404 is restored and
        the next check is 404 again: that is not two misses in a row, so the card stays. A gone mark whose
        answer was not 404, or a replacement card without a valid URL or card, is no evidence either."""
        u = "https://a1.example.org/.well-known/agent-card.json"
        card = lambda at, **kw: signals(
            v1_card(name="N1"),
            host="a1.example.org",
            target="a1.example.org",
            id=None,
            url=u,  # noqa: E731
            attempted_at=at,
            **kw,
        )
        keep = {
            "a0.example.org": signals(
                v1_card(name="N0"),
                host="a0.example.org",
                target="a0.example.org",
                id=None,
                url="https://a0.example.org/.well-known/agent-card.json",
                attempted_at="2026-12-04T01:00:00Z",
            )
        }
        miss = {"status": 404, "attempted_at": "2026-12-02T01:00:00Z", "sources": [], "mcp": [], "card": None}
        old_cache = SC.merge(card("2026-12-01T01:00:00Z"), miss)  # D2: the first 404
        today = SC.merge(old_cache, dict(miss, attempted_at="2026-12-04T01:00:00Z"))  # D4 on the restored D2 cache
        self.assertEqual(today.get("gone_url"), u)  # the scan alone cannot tell
        cases = {
            "old cache joins two misses": (dict(keep, **{"a1.example.org": today}), []),
            "gone mark with a 503": (
                dict(keep, **{"a1.example.org": dict(today, status=503, first_miss_at="2026-12-03T23:00:00Z")}),
                [],
            ),
            "replacement without a URL": (
                dict(keep, **{"a1.example.org": dict(card("2026-12-04T01:00:00Z"), url=None, id="a1.example.org")}),
                [],
            ),
            "two misses after the last reading": (
                dict(keep, **{"a1.example.org": dict(today, first_miss_at="2026-12-03T23:00:00Z")}),
                ["a1.example.org"],
            ),
        }
        for what, (day4, want) in cases.items():
            with self.subTest(what):
                d = tempfile.mkdtemp()
                try:
                    AH.update(d, dict(keep, **{"a1.example.org": card("2026-12-01T01:00:00Z")}), "2026-12-01")
                    AH.update(
                        d, dict(keep, **{"a1.example.org": card("2026-12-03T01:00:00Z")}), "2026-12-03"
                    )  # read again on D3
                    AH.update(d, day4, "2026-12-04")
                    ev = [json.loads(l) for l in open(os.path.join(d, "events.jsonl"))]
                    self.assertEqual(sorted(e["agent"] for e in ev if e["type"] == "card_removed"), want)
                finally:
                    shutil.rmtree(d)

    def test_misses_must_be_in_a_row_and_time_never_goes_back(self):
        """G9-04..06: an old cache restored after a 503, or after a later successful reading (with a day when the
        card was not scanned), never makes two separate 404s a removal, and never moves the history's reading
        back in time; a replacement card counts only by the time it was actually read."""
        u = "https://a1.example.org/.well-known/agent-card.json"
        keep = lambda at: {
            "a0.example.org": signals(
                v1_card(name="N0"),
                host="a0.example.org",
                target="a0.example.org",
                id=None,  # noqa: E731
                url="https://a0.example.org/.well-known/agent-card.json",
                attempted_at=at,
            )
        }
        card = lambda at: signals(
            v1_card(name="N1"), host="a1.example.org", target="a1.example.org", id=None, url=u, attempted_at=at
        )  # noqa: E731
        ans = lambda st, at: {"status": st, "attempted_at": at, "sources": [], "mcp": [], "card": None}  # noqa: E731
        day = lambda n: f"2026-12-0{n}T01:00:00Z"  # noqa: E731

        def run(days):
            d = tempfile.mkdtemp()
            try:
                for n, a1 in enumerate(days, 1):
                    sig = keep(day(n))
                    if isinstance(a1, dict) and "extra" in a1:  # readings of more than one target that day
                        sig.update(a1["extra"])
                    elif a1 is not None:
                        sig["a1.example.org"] = a1
                    AH.update(d, sig, f"2026-12-0{n}")
                ev = [json.loads(l) for l in open(os.path.join(d, "events.jsonl"))]
                return [e["agent"] for e in ev if e["type"] == "card_removed"], AH.H._read_gz(
                    os.path.join(d, "latest.json.gz")
                )
            finally:
                shutil.rmtree(d)

        c1 = card(day(1))
        old = SC.merge(c1, ans(404, day(2)))  # the cache after the first 404
        # 200, 404, 503, then the D2 cache restored and 404
        removed, _ = run([c1, old, SC.merge(old, ans(503, day(3))), SC.merge(old, ans(404, day(4)))])
        self.assertEqual(removed, [])
        # 200, 404, 200, then the D2 cache restored on a day the card was not scanned, then 404
        removed, latest = run([c1, old, card(day(3)), old])
        self.assertEqual(removed, [])
        self.assertEqual(latest["a1.example.org"]["checked_at"], day(3))  # the D3 reading is kept
        removed, _ = run([c1, old, card(day(3)), old, SC.merge(old, ans(404, day(5)))])
        self.assertEqual(removed, [])
        # the normal case still removes: 200, 404, 404
        removed, _ = run([c1, old, SC.merge(old, ans(404, day(3)))])
        self.assertEqual(removed, ["a1.example.org"])
        # G10-01: A read, A missing, B (same id) read on D3, the D2 cache of A restored on a day it was not
        # scanned, then 404 again: B is kept and nothing is removed
        ua = "https://a1.example.org/.well-known/agent.json"
        ca = lambda at: dict(card(at), url=ua)  # noqa: E731
        old_a = SC.merge(ca(day(1)), ans(404, day(2)))
        removed, latest = run([ca(day(1)), old_a, card(day(3)), old_a, SC.merge(old_a, ans(404, day(5)))])
        self.assertEqual(removed, [])
        self.assertEqual((latest["a1.example.org"]["url"], latest["a1.example.org"]["checked_at"]), (u, day(3)))
        # G10-02: 200, 200, 404, then an older cache restored whose check answers 503, then the first-404 cache
        # restored and 404: the 503 attempt is kept, so the two 404s are not in a row
        c2 = card(day(2))
        miss3 = SC.merge(c2, ans(404, day(3)))
        removed, latest = run([c1, c2, miss3, SC.merge(c1, ans(503, day(4)))])
        self.assertEqual(
            (
                latest["a1.example.org"]["checked_at"],
                latest["a1.example.org"]["attempted_at"],
                latest["a1.example.org"]["reachable"],
            ),
            (day(2), day(4), False),
        )
        removed, _ = run([c1, c2, miss3, SC.merge(c1, ans(503, day(4))), SC.merge(miss3, ans(404, day(5)))])
        self.assertEqual(removed, [])
        # G11-01: the cache is lost on D3 and the check answers 503 (a signal without a card); the D2 cache is
        # restored on D4 and answers 404: the D3 attempt is in the history, so the two 404s are not in a row
        lost = SC.merge(None, dict(ans(503, day(3)), target="a1.example.org"))
        removed, latest = run([c1, old, lost])
        self.assertEqual(
            (
                latest["a1.example.org"]["checked_at"],
                latest["a1.example.org"]["attempted_at"],
                latest["a1.example.org"]["reachable"],
            ),
            (day(1), day(3), False),
        )
        removed, _ = run([c1, old, lost, SC.merge(old, ans(404, day(4)))])
        self.assertEqual(removed, [])
        # G12-01: the same card is also reached through a seed with its exact URL. On D3 the host's cache is lost
        # and its check answers 503 while the seed's D1 reading is still cached: the D3 attempt is recorded anyway
        seed = dict(c1, target=u)
        d3 = {"extra": {"a1.example.org": lost, u: seed}}
        removed, latest = run([c1, old, d3])
        self.assertEqual(
            (latest["a1.example.org"]["attempted_at"], latest["a1.example.org"]["reachable"]), (day(3), False)
        )
        removed, _ = run([c1, old, d3, SC.merge(old, ans(404, day(4)))])
        self.assertEqual(removed, [])
        # G13-01: the other way round: the seed with the exact URL has no cache and answers 503 on D3
        d3b = {"extra": {u: SC.merge(None, dict(ans(503, day(3)), target=u))}}
        removed, _ = run([c1, old, d3b, SC.merge(old, ans(404, day(4)))])
        self.assertEqual(removed, [])
        # a replacement card read on D1 but attempted on D4 is not a reading after D3
        repl = dict(
            signals(
                v1_card(name="N9"),
                host="a1.example.org",
                target="a1.example.org",
                id=None,
                url="https://a1.example.org/agent.json",
                attempted_at=day(4),
                checked_at=day(1),
            ),
            reachable=False,
        )
        removed, _ = run([c1, card(day(2)), card(day(3)), repl])
        self.assertEqual(removed, [])

    def test_the_scan_marks_exactly_which_card_is_gone(self):
        miss = {"status": 404, "attempted_at": "2026-12-16T00:00:00Z", "sources": [], "mcp": [], "card": None}
        first = SC.merge(signals(v1_card(), checked_at="2026-12-15T00:00:00Z"), miss)
        self.assertEqual(
            (first["misses"], first["first_miss_at"], first.get("gone_url")), (1, "2026-12-16T00:00:00Z", None)
        )
        s = SC.merge(first, dict(miss, attempted_at="2026-12-17T00:00:00Z"))
        self.assertEqual(
            (s.get("card"), s.get("gone_url"), s.get("first_miss_at")), (None, CARD, "2026-12-16T00:00:00Z")
        )
        back = SC.merge(first, dict(miss, status=503, attempted_at="2026-12-17T00:00:00Z"))
        self.assertEqual((back["misses"], back["first_miss_at"]), (0, None))  # any other answer starts the count again


class Order(unittest.TestCase):
    def test_scan_order_never_changes_the_history(self):
        """The same readings arriving in any order (and one card read through two targets) give
        byte-identical history files and the same chosen record."""
        rnd = random.Random(4)
        recs = [
            (
                f"t{i}",
                signals(
                    v1_card(name=f"N{i}"),
                    host=f"a{i}.example.org",
                    id=None,
                    url=f"https://a{i}.example.org/.well-known/agent-card.json",
                ),
            )
            for i in range(6)
        ]
        recs += [
            ("dup1", signals(v1_card(name="Old"), url=CARD, checked_at="2026-12-16T00:00:00Z")),
            ("dup2", signals(v1_card(name="New"), url=CARD, checked_at="2026-12-17T00:00:00Z")),
        ]
        tie = "https://tie.example.org/.well-known/agent-card.json"  # same time, same card, different side readings
        recs += [
            (
                "tie1",
                signals(
                    v1_card(),
                    host="tie.example.org",
                    url=tie,
                    reachable=True,
                    attempted_at="2026-12-17T01:00:00Z",
                    checked_at="2026-12-17T00:00:00Z",
                    docs=True,
                ),
            ),
            (
                "tie2",
                signals(
                    v1_card(),
                    host="tie.example.org",
                    url=tie,
                    reachable=False,
                    attempted_at="2026-12-17T02:00:00Z",
                    docs="unknown",
                ),
            ),
        ]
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
    def test_replay_tree_builds_the_shared_search(self):
        import replay
        import subprocess
        from unittest.mock import patch

        # Import in a fresh process so modules from the checkout cannot satisfy a missing file.
        with patch.object(os, "symlink"):
            tree = replay.tree()
        self.addCleanup(shutil.rmtree, tree)
        run = subprocess.run(
            [sys.executable, "-c", "import agent_build as b; print(b.index_page([], '../', 0))"],
            cwd=os.path.join(tree, "agents"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=dict(os.environ, PYTHONUTF8="1"),
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('<script data-part="search">', run.stdout)
        self.assertIn("function classify(", run.stdout)

    def test_oversize_blocks_site_before_cache_build_and_upload(self):
        import yaml
        import subprocess
        from pathlib import Path
        from unittest.mock import patch

        root = Path(HERE).parents[1]
        jobs = yaml.safe_load((root / ".github/workflows/mcp-score.yml").read_text(encoding="utf-8"))["jobs"]
        agent = jobs["settle"]
        build = next(s for s in agent["steps"] if s.get("id") == "agent_build")
        steps = agent["steps"]
        with tempfile.TemporaryDirectory() as d:
            output = Path(d, "outputs")
            cache = Path(d, "agents/api/suggest.json")
            cache.parent.mkdir(parents=True)
            for name in ("查" * 200000, random.Random(42).randbytes(180000).hex()):
                output.write_text("")
                with patch.dict(os.environ, SUGGEST_OUTPUT=str(output)):
                    with self.assertRaisesRegex(SystemExit, "too large"):
                        B.suggestions([["example.org", name]])
                self.assertEqual(output.read_text().strip(), "oversize=true")
                cache.write_text(json.dumps({"agents": [["example.org", name]]}, ensure_ascii=False), encoding="utf-8")
                run = subprocess.run(
                    [sys.executable, str(root / "agents/site_check.py"), "size", d], capture_output=True
                )
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(b"suggest.json too large", run.stderr)
            with patch.dict(os.environ, SUGGEST_OUTPUT=str(output)):
                output.write_text("")
                B.suggestions([["example.org", "Demo"]])
                self.assertEqual(output.read_text(), "")
        self.assertIn('export SUGGEST_OUTPUT="$GITHUB_OUTPUT"', build["run"])
        self.assertIn("agents", agent["needs"])
        stop = next(s for s in steps if s.get("if") == "steps.agent_build.outputs.oversize == 'true'")
        self.assertEqual(stop["run"], "exit 1")
        self.assertFalse(stop.get("continue-on-error"))
        size = next(i for i, step in enumerate(steps) if step.get("run") == "python agents/site_check.py size _agents")
        self.assertFalse(steps[size].get("continue-on-error"))
        self.assertEqual(steps[size - 1]["with"]["path"], "_agents")
        self.assertLess(steps.index(build), steps.index(stop))
        self.assertLess(steps.index(stop), size - 1)
        self.assertLess(size, next(i for i, step in enumerate(steps) if step.get("name") == "Build site"))
        upload = next(step for step in steps if "upload-pages-artifact" in step.get("uses", ""))
        self.assertNotRegex(upload.get("if", ""), r"always\(|!cancelled\(|failure\(")

    def test_suggestions_have_only_full_ids_and_names_and_both_byte_limits(self):
        row = ["a.example/team/One", "小助手", "company", 100]
        self.assertEqual(json.loads(B.suggestions([row])), {"agents": [row[:2]]})
        with self.assertRaisesRegex(SystemExit, "too large"):
            B.suggestions([["a.example", "查" * 200000]])
        noisy = random.Random(42).randbytes(180000).hex()
        with self.assertRaisesRegex(SystemExit, "too large"):
            B.suggestions([["a.example", noisy]])

    def test_directory_search_and_who_anchor(self):
        page = B.index_page([], "../", 0)
        for text in (
            "Check another agent",
            "查对方",
            "Filter this list",
            "在名单里筛选",
            'id="who"',
            'id="how"',
            'addEventListener("hashchange",openWho);openWho()',
            "w.open=true",
        ):
            self.assertIn(text, page)

    def test_one_shared_search_on_both_homes_directories_and_404(self):
        import build
        from pathlib import Path

        root = Path(B.HERE).parent
        pages = [(root / f).read_text(encoding="utf-8") for f in ("index.html", "zh/index.html", "404.html")]
        named = [
            {
                "id": f"{x}.example",
                "url": "",
                "name": x,
                "provider": "",
                "transparency": {"score": 50},
                "continuity": {"first_seen": None},
                "identity": {"domain_claim": "unknown", "card_signature": "unsigned"},
            }
            for x in ("one", "two", "three", "four")
        ]
        pages += [build.index_page([], "../", 0), B.index_page(named, "../", 0)]
        self.assertIn(
            "<h1>"
            + B.T(
                "Check another agent: <em>who it is, who sent it</em>",
                '查对方：<em>它是谁，<span class="nw">谁派它来的</span></em>',
            )
            + "</h1>",
            pages[-1],
        )
        forms, scripts = [], set()
        search = (root / "assets/search.js").read_text(encoding="utf-8")
        for i, page in enumerate(pages):
            self.assertEqual(page.count('role="search"'), 1)
            self.assertEqual(page.count('id="hq"'), 1)
            self.assertNotRegex(page, r'id="(?:aq|nq|q|results|asug)"')
            form = re.search(r'<form class="hsearch".*?</form>', page, re.S)[0]
            forms.append(form)
            other = page is pages[-1]  # the page for checking another agent: agents only
            hints = (
                ('data-en="Their name, website or ID"', 'data-zh="输入对方的名字、网址或编号"', 'data-only="agents"')
                if other
                else (
                    'data-en="Enter a name, URL, install command or ID"',
                    'data-zh="输入名称、网址、安装命令或编号"',
                    'data-n="npx @playwright/mcp"',
                )
            )
            for token in ('type="submit"', 'id="hsug"', 'id="hv"', 'id="examples"', *hints):
                self.assertIn(token, form)
            self.assertEqual(form.count("agents/a/"), 3 if other else 2)
            self.assertEqual(form.count("data-n="), 0 if other else 3)
            urls = re.findall(r'<script (?:defer )?src="[^"]*(mcp/dawn[.]js[?]v=[0-9a-f]{10})"', page)
            self.assertEqual(len(urls), 0 if i < 2 else 1)
            self.assertNotIn("assets/search.js", page)
            scripts.update(urls)
            self.assertEqual(page.count(search), 1)
        self.assertEqual(len(scripts), 1)
        for page in (build.privacy_page(), build.use_page("../../"), B.verify_page("../../")):
            self.assertNotIn('role="search"', page)
            self.assertNotIn("assets/search.js", page)
            self.assertNotIn(search, page)

    def test_only_a_complete_build_reaches_the_site(self):
        import site_check

        d = tempfile.mkdtemp()
        try:
            json.dump({"h": signals(v1_card()), "o": other()}, open(os.path.join(d, "s.json"), "w"))
            B.main(os.path.join(d, "s.json"), os.path.join(d, "out"))
            self.assertEqual(site_check.check(os.path.join(d, "out")), [])
            for f in (
                "agents/api/o.example.org.json",
                "agents/a/agent.example.com/index.html",
                "agents/index.html",
                "agents/api/index.json",
            ):
                p = os.path.join(d, "out", f)
                raw = open(p, "rb").read()
                os.remove(p)
                self.assertNotEqual(site_check.check(os.path.join(d, "out")), [], f)
                open(p, "wb").write(raw)
            for f, cut in (
                ("agents/api/o.example.org.json", 1),
                ("agents/api/o.example.org.json", 0),
                ("agents/a/o.example.org/index.html", 40),
                ("agents/index.html", 30),
                ("agents/verify/index.html", 0),
                ("agents/delegation/index.html", 50),
                ("agents/agents.css", 0),
            ):
                p = os.path.join(d, "out", f)
                raw = open(p, "rb").read()
                open(p, "wb").write(raw[:cut])  # restored only in part
                self.assertNotEqual(site_check.check(os.path.join(d, "out")), [], (f, cut))
                open(p, "wb").write(raw)
            p = os.path.join(d, "out", "agents/api/o.example.org.json")
            raw = open(p, "rb").read()
            open(p, "wb").write(raw.replace(b'"id": "o.example.org"', b'"id": "x.example.org"'))
            self.assertNotEqual(site_check.check(os.path.join(d, "out")), [])
            open(p, "wb").write(raw)
            self.assertEqual(site_check.check(os.path.join(d, "out")), [])
            with open(os.path.join(d, "out", "agents/api/suggest.json"), encoding="utf-8") as f:
                rows = json.load(f)["agents"]
            self.assertEqual({a[0] for a in rows}, {"agent.example.com", "o.example.org"})
            self.assertTrue(all(len(a) == 2 for a in rows))
            p = os.path.join(d, "out", "agents/api/suggest.json")
            raw = open(p, "rb").read()
            os.remove(p)
            self.assertNotEqual(site_check.check(os.path.join(d, "out")), [], "suggest.json")
            open(p, "wb").write(raw)
            from pathlib import Path

            for path in Path(d, "out", "agents", "a").rglob("index.html"):
                html = path.read_text(encoding="utf-8")
                self.assertIn(B.MB.nav_links("../" * (len(path.relative_to(Path(d, "out")).parts) - 1), B.T), html)
                self.assertNotIn('role="search"', html)
        finally:
            shutil.rmtree(d)
        wf = open(os.path.join(HERE, "..", "..", ".github", "workflows", "mcp-score.yml"), encoding="utf-8").read()
        self.assertIn("python agents/site_check.py _agents; then cp -r _agents/agents _site/", wf)
        src = open(os.path.join(HERE, "..", "site_check.py"), encoding="utf-8").read()
        self.assertEqual(
            re.findall(r"^import (.*)$", src, re.M), ["gzip, json, os, re, sys, urllib.error, urllib.request"]
        )  # runs without the agents job's packages


def files(d):
    out = {}
    for root, _, fs in os.walk(d):
        for f in fs:
            p = os.path.join(root, f)
            raw = open(p, "rb").read()
            try:
                out[os.path.relpath(p, d)] = gzip.decompress(raw) if f.endswith(".gz") else raw
            except (OSError, EOFError):
                out[os.path.relpath(p, d)] = raw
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
        return {
            "o": other(),
            "h": signals(v1_card(name=name), attempted_at=d + "T01:00:00Z", checked_at=d + "T01:00:00Z"),
        }

    def setUp(self):
        self.base = self.enterContext(tempfile.TemporaryDirectory())
        for n, name in ((1, "A"), (2, "B"), (3, "D")):  # every day has events
            AH.update(self.base, self.day(n, name), f"2026-12-{n:02d}")
        self.want = self.run_clean(self.base, 4)
        self.empty = self.enterContext(tempfile.TemporaryDirectory())
        self.want_first = self.run_clean(self.empty, 1)

    def tearDown(self):
        AH.H._step = lambda name: None  # noqa: E731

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
                            sig = os.path.join(self.enterContext(tempfile.TemporaryDirectory()), "sig.json")
                            json.dump(self.day(n, "C"), open(sig, "w"))
                            with self.assertRaises(SystemExit):  # and is never built from
                                B.main(sig, os.path.join(d, "out"), d)
                        try:
                            AH.update(d, self.day(n, "C"), f"2026-12-{n:02d}")
                        except SystemExit as e:
                            self.fail(f"the run after an interrupted write stopped: {e}")
                        self.assertEqual(AH.H.verify(d), [])
                        self.assertEqual(files(d), want)
                    finally:
                        shutil.rmtree(d)

    def test_recovery_itself_can_stop_and_run_again(self):
        """Each undo step really runs and is really stopped, on day 4 and on the first day; the next run then
        writes exactly what an uninterrupted run writes."""
        cases = [
            (self.base, 4, self.want, "manifest", "manifest.jsonl", "undo manifest.jsonl"),
            (self.base, 4, self.want, "events", "events.jsonl", "undo events.jsonl"),
            (self.base, 4, self.want, "events", None, "undo snapshot"),
            (self.base, 4, self.want, "events", None, "undo latest"),
            (self.empty, 1, self.want_first, "manifest", "manifest.jsonl", "undo manifest.jsonl"),
            (self.empty, 1, self.want_first, "events", "events.jsonl", "undo events.jsonl"),
            (self.empty, 1, self.want_first, "events", None, "undo snapshot"),
        ]
        for src, n, want, step, tear, undo in cases:
            with self.subTest(day=n, stop=undo):
                d = self.stopped(src, n, step, tear)
                try:

                    def stop(name):
                        if name == undo:
                            raise Stop()

                    AH.H._step = stop
                    try:
                        with self.assertRaises(Stop):
                            AH.H.recover(d)
                    finally:
                        AH.H._step = lambda name: None  # noqa: E731
                    try:
                        AH.update(d, self.day(n, "C"), f"2026-12-{n:02d}")
                    except SystemExit as e:
                        self.fail(f"the run after a stopped recovery refused to continue: {e}")
                    self.assertEqual(AH.H.verify(d), [])
                    self.assertEqual(files(d), want)
                finally:
                    shutil.rmtree(d)

    def assert_left_alone(self, d):
        """Nothing changes, the history update stops, and nothing is built."""
        before = files(d)
        self.assertEqual(AH.H.recover(d), [])
        self.assertEqual(files(d), before)
        with self.assertRaises(SystemExit):
            AH.update(d, self.day(4, "C"), "2026-12-04")
        self.assertEqual(files(d), before)
        self.assertNotEqual(AH.H.verify(d), [])
        sig = os.path.join(self.enterContext(tempfile.TemporaryDirectory()), "sig.json")
        json.dump(self.day(4, "C"), open(sig, "w"))
        with self.assertRaises(SystemExit):
            B.main(sig, os.path.join(d, "out"), d)
        self.assertEqual(files(d), before)

    def test_a_written_day_with_contradicting_evidence_is_left_alone(self):
        """Day 4's manifest line was written completely but something else disagrees: neither finished nor
        unfinished can be shown, so no file changes."""

        def extra_line_break(d):
            open(os.path.join(d, "manifest.jsonl"), "ab").write(b"\n")

        def snapshot_damaged(d):
            p = os.path.join(d, "snapshots", "2026-12-04.json.gz")
            AH.H._write_gz(p, gzip.decompress(open(p, "rb").read()).replace(b'"C"', b'"Z"'))

        def two_lines(d):
            p = os.path.join(d, "manifest.jsonl")
            last = open(p, "rb").read().splitlines()[-1]
            open(p, "ab").write(last + b"\n")

        def not_gzip(d):
            open(os.path.join(d, "snapshots", "2026-12-04.json.gz"), "wb").write(b"not a gzip file")

        for what, hurt in {
            "extra line break": extra_line_break,
            "snapshot damaged": snapshot_damaged,
            "line written twice": two_lines,
            "snapshot not gzip": not_gzip,
        }.items():
            with self.subTest(case=what):
                d = self.stopped(self.base, 4, "manifest")
                try:
                    hurt(d)
                    self.assert_left_alone(d)
                finally:
                    shutil.rmtree(d)

    def test_a_finished_write_whose_confirmation_stopped_is_kept(self):
        """G9-01: recovery confirms day 4 and stops before it is done: the next run keeps day 4 and goes on."""
        d = self.stopped(self.base, 4, "manifest")
        try:

            def stop(name):
                if name == "confirm pending":
                    raise Stop()

            AH.H._step = stop
            try:
                with self.assertRaises(Stop):
                    AH.H.recover(d)
            finally:
                AH.H._step = lambda name: None  # noqa: E731
            try:
                self.assertEqual(AH.update(d, self.day(4, "C"), "2026-12-04"), {"date": "2026-12-04", "skipped": True})
            except SystemExit as e:
                self.fail(f"a finished day was not accepted after its confirmation stopped: {e}")
            self.assertEqual(AH.H.verify(d), [])
            self.assertEqual(files(d), self.want)
            AH.update(d, self.day(5, "E"), "2026-12-05")
            self.assertEqual(AH.H.verify(d), [])
        finally:
            shutil.rmtree(d)

    def test_a_first_day_record_beside_older_days_changes_nothing(self):
        """G9-02: a record that claims an empty history while snapshots of other days exist."""
        d = self.copy(self.base)
        try:
            for f in ("manifest.jsonl", "events.jsonl"):
                os.remove(os.path.join(d, f))
            open(os.path.join(d, "pending.json"), "w").write(
                json.dumps(
                    {
                        "date": "2026-12-04",
                        "prev_chain": "0" * 64,
                        "manifest_size": 0,
                        "events_size": 0,
                        "latest_sha256": None,
                    }
                )
            )
            self.assert_left_alone(d)
        finally:
            shutil.rmtree(d)

    def test_an_untrustworthy_pending_record_changes_nothing(self):
        """A pending record that is incomplete, names a finished day, does not follow the last finished
        day, claims sizes the files do not have, or has no intact copy of the previous latest: nothing is
        changed, and both the history update and the build stop."""

        def edit(**kw):
            def f(d):
                p = os.path.join(d, "pending.json")
                pend = json.load(open(p))
                pend.update(kw)
                for k, v in list(pend.items()):
                    if v == "DROP":
                        del pend[k]
                open(p, "w").write(json.dumps(pend))

            return f

        def day_end(d, day):
            n = 0
            for l in open(os.path.join(d, "events.jsonl"), "rb").read().splitlines(keepends=True):
                if json.loads(l)["date"] <= day:
                    n += len(l)
            return n

        def bad_prev(d):
            open(os.path.join(d, "latest.json.gz.prev"), "wb").write(b"x")
            open(os.path.join(d, "latest.json.gz"), "wb").write(b"y")

        cases = {
            "only a date": lambda d: open(os.path.join(d, "pending.json"), "w").write('{"date": "2026-12-04"}'),
            "sizes missing": edit(manifest_size="DROP", events_size="DROP"),
            "a finished day": edit(date="2026-12-03"),
            "another chain": edit(prev_chain="1" * 64),
            "manifest longer than the file": edit(manifest_size=10**9),
            "manifest size inside a line": edit(manifest_size=5),
            "events size as text": edit(events_size="12"),
            "no copy of the previous latest": bad_prev,
            "events size zero": edit(events_size=0),
            "events size at the end of an earlier day": lambda d: edit(events_size=day_end(d, "2026-12-02"))(d),
            "no previous latest claimed": edit(latest_sha256=None),
            "manifest line as a list": lambda d: (
                open(os.path.join(d, "manifest.jsonl"), "ab").write(b"[]\n")
                and edit(manifest_size=os.path.getsize(os.path.join(d, "manifest.jsonl")))(d)
            ),
            "empty record": lambda d: open(os.path.join(d, "pending.json"), "w").close(),
            "impossible date": edit(date="2026-99-99"),
        }
        for what, hurt in cases.items():
            with self.subTest(pending=what):
                d = self.stopped(self.base, 4, "events")
                try:
                    hurt(d)
                    self.assert_left_alone(d)
                finally:
                    shutil.rmtree(d)

    def test_every_history_writer_checks_first(self):
        src = open(os.path.join(HERE, "..", "..", "mcp-score", "history.py"), encoding="utf-8").read()
        self.assertIn("    last = prepare(hdir)\n", src)  # the MCP score's history
        self.assertIn(
            "last = H.prepare(hdir)", open(os.path.join(HERE, "..", "agent_history.py"), encoding="utf-8").read()
        )
        d = self.copy(self.base)
        try:
            p = os.path.join(d, "events.jsonl")
            raw = open(p, "rb").read()
            open(p, "wb").write(raw[:-1])
            self.assertIn("events.jsonl does not end with a line break", AH.H.verify(d))
            with self.assertRaises(SystemExit):
                AH.H.prepare(d)
        finally:
            shutil.rmtree(d)

    def test_a_changed_finished_day_is_never_repaired(self):
        def lines(d, f):
            return open(os.path.join(d, f), "rb").read().splitlines()

        def put(d, f, ls):
            open(os.path.join(d, f), "wb").write(b"\n".join(ls) + b"\n")

        damage = {
            "event changed": lambda d: put(
                d, "events.jsonl", [lines(d, "events.jsonl")[0][:-1] + b',"x":1}'] + lines(d, "events.jsonl")[1:]
            ),
            "first event broken": lambda d: put(
                d, "events.jsonl", [lines(d, "events.jsonl")[0][:5]] + lines(d, "events.jsonl")[1:]
            ),
            "last event broken": lambda d: put(
                d, "events.jsonl", lines(d, "events.jsonl")[:-1] + [lines(d, "events.jsonl")[-1][:5]]
            ),
            "last event removed": lambda d: put(d, "events.jsonl", lines(d, "events.jsonl")[:-1]),
            "snapshot changed": lambda d: AH.H._write_gz(
                os.path.join(d, "snapshots", "2026-12-02.json.gz"),
                gzip.decompress(open(os.path.join(d, "snapshots", "2026-12-02.json.gz"), "rb").read()).replace(
                    b'"B"', b'"Z"'
                ),
            ),
            "first manifest line broken": lambda d: put(
                d, "manifest.jsonl", [lines(d, "manifest.jsonl")[0][:10]] + lines(d, "manifest.jsonl")[1:]
            ),
            "last manifest line broken": lambda d: put(
                d, "manifest.jsonl", lines(d, "manifest.jsonl")[:-1] + [lines(d, "manifest.jsonl")[-1][:10]]
            ),
            "last finished day removed": lambda d: put(d, "manifest.jsonl", lines(d, "manifest.jsonl")[:-1]),
            "manifest field missing": lambda d: put(
                d, "manifest.jsonl", [b'{"date": "2026-12-01"}'] + lines(d, "manifest.jsonl")[1:]
            ),
            "manifest removed": lambda d: os.remove(os.path.join(d, "manifest.jsonl")),
            "pending record damaged": lambda d: open(os.path.join(d, "pending.json"), "w").write("{"),
            "rules changed in the manifest": lambda d: put(
                d,
                "manifest.jsonl",
                [lines(d, "manifest.jsonl")[0].replace(b'"rules": "', b'"rules": "x')] + lines(d, "manifest.jsonl")[1:],
            ),
            "manifest without its last line break": lambda d: (
                put(d, "manifest.jsonl", lines(d, "manifest.jsonl"))
                or open(os.path.join(d, "manifest.jsonl"), "r+b").truncate(
                    os.path.getsize(os.path.join(d, "manifest.jsonl")) - 1
                )
            ),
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


class DelegationPage(unittest.TestCase):
    def test_the_copyable_file_is_valid_json_with_a_delegates_list(self):
        from html import unescape

        html = B.verify_page("../../")  # owners list the agents they send where they prove an agent is theirs
        block = unescape(re.search(r'<pre class="codeblk" id="delegfile">(.*?)</pre>', html, re.S).group(1))
        doc = json.loads(block)
        self.assertEqual(sorted(doc["delegates"][0]), ["agent", "declared_actions", "expires_at"])
        claim = unescape(re.search(r'<pre class="codeblk" id="claimfile">(.*?)</pre>', html, re.S).group(1))
        self.assertEqual(list(json.loads(claim)), ["agents"])

    def test_a_copy_button_is_never_pressed_against_its_text(self):
        # The button belongs in the bar on top of the box, not right below the text. / 复制按钮放在框顶部，不贴在正文下面。
        for html in (B.verify_page("../../"), B.cite_section({"id": "example.com", "identity": {}})):
            self.assertNotRegex(html, r"</(?:pre|blockquote)>\s*<button")
            self.assertEqual(
                html.count('class="copy"'),
                len(re.findall(r'<div class="bar"><b>(?:(?!</div>).)*?<button class="copy"', html)),
            )


class CheckAnAgent(unittest.TestCase):
    """One page answers who an agent is and who sent it."""

    def prof(self, listed=(), domain_claim="verified", changes=0):
        return {
            "id": "a.example.com",
            "url": "https://a.example.com/.well-known/agent-card.json",
            "name": "A",
            "description": "",
            "checked_at": None,
            "transparency": {"score": 80, "passed": 1, "total": 2, "checks": [], "tips": []},
            "identity": {"domain_claim": domain_claim, "card_signature": "unsigned"},
            "continuity": {"first_seen": "2026-12-01", "changes_30d": changes, "events": []},
            "reliability": {"reachable": True, "observed_days_30d": 0, "availability_30d": None},
            "reputation": B.REPUTATION,
            "listed_by": list(listed),
            "page": "https://synthfide.com/agents/a/a.example.com/",
            "usage_30d": None,
        }

    def test_listed_by_reads_the_newest_verified_day(self):
        import history as H

        d = tempfile.mkdtemp()
        try:
            card = "https://a.example.com/.well-known/agent-card.json"
            os.makedirs(os.path.join(d, "snapshots"))
            H.commit(
                d,
                "2026-12-17",
                "delegation-1",
                {
                    "acme.com": {
                        "agents": {card: {"declared_actions": ["quote"], "expires_at": None}},
                        "list_seen_at": "2026-12-17T10:00:00Z",
                    },
                    "empty.org": {"agents": {}, "list_seen_at": "2026-12-17T11:00:00Z"},
                },
                [],
                None,
            )
            got = B.listed_by(d)
            self.assertEqual(list(got), [card])
            self.assertEqual(got[card][0]["website"], "acme.com")
            self.assertEqual(got[card][0]["actions"], ["quote"])
            with open(os.path.join(d, "events.jsonl"), "a") as f:  # a record that no longer verifies is not shown
                f.write("{}\n")
            self.assertIsNone(B.listed_by(d))
            os.remove(os.path.join(d, "manifest.jsonl"))  # files without a manifest are damage, not an empty record
            self.assertIsNone(B.listed_by(d))
        finally:
            shutil.rmtree(d)
        self.assertEqual(B.listed_by(None), {})  # nothing recorded yet: nothing known, not an error

    def test_summary_is_one_sentence_on_whose_card_and_who_lists_it(self):
        from datetime import datetime, timezone

        now = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)
        x = {
            "website": "acme.com",
            "actions": ["quote"],
            "expires_at": None,
            "observed_at": "2026-12-17T10:00:00Z",
            "evidence": "https://acme.com/.well-known/synthfide.json",
        }
        s = B.summary(self.prof([x]), now)
        self.assertIn(
            "Its card is publicly claimed by a.example.com; acme.com publicly listed it as their agent when last read (dates below).",
            s,
        )
        p = self.prof([x])
        p["url"] = "https://bot.a.example.com/.well-known/agent-card.json"
        p["identity"]["claim_url"] = "https://a.example.com/.well-known/synthfide.json"
        self.assertIn("claimed by a.example.com;", B.summary(p, now))  # the domain that claimed it, not the card's host
        self.assertNotIn("really belongs", s)  # a listing is a public statement, not proof
        s = B.summary(self.prof([dict(x, expires_at="2026-12-17")], domain_claim="unverified"), now)
        self.assertIn("has not claimed it", s)
        self.assertIn(
            "no website we know of", s
        )  # a listing that ended with 2026-12-17 (UTC) no longer counts on the 18th
        s = B.summary(dict(self.prof(), listed_by=None), now)
        self.assertIn("who sent it cannot be checked right now", s)

    def test_a_listing_ends_at_its_exact_time(self):
        from datetime import datetime, timezone

        L = lambda w, e: {"website": w, "actions": [], "expires_at": e, "observed_at": None, "evidence": "e"}  # noqa: E731
        p = self.prof(
            [
                L("acme.com", "2026-12-18T08:00:00Z"),
                L("b.org", "2026-12-18"),
                L("c.net", "garbage"),
                L("d.io", ""),
                L("e.dev", "2026-12-19T00:00:00"),
                L("f.app", 0),
                L("g.ai", "2026-12-19T01:00:00+02:00"),
                L("h.co", None),
            ]
        )
        got = [x["website"] for x in B.live_listings(p, datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc))]
        # a date holds to the end of that UTC day; a time needs its zone; anything unreadable, empty or not text has ended
        self.assertEqual(got, ["b.org", "g.ai", "h.co"])
        far = self.prof([L("x.org", "9999-12-31"), L("y.org", "+010000-01-01T00:00:00.000Z")])
        self.assertEqual(
            len(B.live_listings(far, datetime(2026, 12, 18, tzinfo=timezone.utc))), 2
        )  # the latest dates never end
        odd = self.prof(
            [
                L("x.org", "+010000-99-99T00:00:00.000Z"),
                L("y.org", "+010000-01-01T.Z"),
                L("z.org", "+010000-02-30T00:00:00Z"),
            ]
        )
        self.assertEqual(
            B.live_listings(odd, datetime(2026, 12, 18, tzinfo=timezone.utc)), []
        )  # not a real time: ended
        huge = self.prof([L("x.org", "+" + "1" * 4301 + "-01-01T00:00:00Z")])
        self.assertEqual(
            len(B.live_listings(huge, datetime(2026, 12, 18, tzinfo=timezone.utc))), 1
        )  # no error on any length

    def test_profile_has_both_parts_and_asks_only_for_the_website(self):
        html = B.agent_page(self.prof(), "../../../")
        self.assertIn('<section id="is">', html)
        self.assertIn('<section id="who">', html)
        self.assertIn(
            '<input type="hidden" name="agent" value="https://a.example.com/.well-known/agent-card.json">', html
        )
        self.assertNotIn("公司", html)
        self.assertLess(html.index('class="verdict"'), html.index('class="sub"'))  # the answer comes first
        self.assertEqual(re.findall(r'<section id="(\w+)"><h2>', html), ["is", "who", "reach"])  # three parts

    def test_old_address_moves_to_the_check(self):
        html = B.delegation_page("../../")
        self.assertIn('http-equiv="refresh" content="0; url=../../agents/#who"', html)
        idx = B.index_page([], "../", 1)
        self.assertIn('<details class="fold" id="who">', idx)
        self.assertIn('id="delegform"', idx)


if __name__ == "__main__":
    unittest.main()


class ReplayRules(unittest.TestCase):
    """Gate 3 counts a bug as caught only when an assertion of its test failed: in the test method itself or a
    test's assert_ helper. A failure anywhere else, or a vitest failure that is not an assertion, is no evidence."""

    def test_only_the_tests_own_assertions_count(self):
        import replay as RP

        d = tempfile.mkdtemp()
        try:
            t = os.path.join(d, "agents", "tests")
            os.makedirs(t)
            open(os.path.join(t, "_replay_runner.py"), "w").write(RP.RUNNER)
            open(os.path.join(d, "agents", "code_under_test.py"), "w").write(
                "def f():\n    assert False, 'inside the code'\n\ndef assert_valid():\n    assert False, 'a check in the code'\n"
            )
            open(os.path.join(t, "test_agents.py"), "w").write(
                "import os, sys, unittest\nsys.path.insert(0, os.path.join(os.getcwd(), '..'))\nfrom code_under_test import f, assert_valid\n\n"
                "def fixture(tc):\n    tc.assertEqual(1, 2)\n\n"
                "class X(unittest.TestCase):\n"
                "    def assert_same(self, a, b):\n        self.assertEqual(a, b)\n"
                "    def test_direct(self):\n        self.assertEqual(1, 2)\n"
                "    def test_fixture(self):\n        fixture(self)\n"
                "    def test_assert_helper(self):\n        self.assert_same(1, 2)\n"
                "    def test_code_assert(self):\n        f()\n"
                "    def test_code_assert_helper_name(self):\n        assert_valid()\n"
                "    def test_ok(self):\n        pass\n\n"
                "class Y(unittest.TestCase):\n"
                "    def assert_fixture(self):\n        self.assertEqual(1, 2)\n"
                "    def setUp(self):\n        self.assert_fixture()\n"
                "    def test_never_ran(self):\n        pass\n"
            )
            names = (
                "X.test_direct",
                "X.test_fixture",
                "X.test_assert_helper",
                "X.test_code_assert",
                "X.test_code_assert_helper_name",
                "X.test_ok",
                "Y.test_never_ran",
            )
            got = {m: RP.run(d, m)[0] for m in names}
            self.assertEqual(
                got,
                {
                    "X.test_direct": "fail",
                    "X.test_fixture": "error",
                    "X.test_assert_helper": "fail",
                    "X.test_code_assert": "error",
                    "X.test_code_assert_helper_name": "error",
                    "X.test_ok": "pass",
                    "Y.test_never_ran": "error",
                },
            )
        finally:
            shutil.rmtree(d)

    def test_a_vitest_failure_counts_only_as_an_assertion(self):
        """Only an expect that failed inside the test's own it(...) block counts; read from the stack."""
        import replay as RP

        src = 'describe("x", () => {\n  beforeEach(() => {\n    expect(1).toBe(2);\n  });\n  it("t", () => {\n    expect(1).toBe(3);\n  });\n});\n'
        span = RP.it_span(src, "t")
        lines = lambda sp: sp and tuple(x if isinstance(x, int) else x[0] for x in sp)  # noqa: E731
        self.assertEqual(lines(span), (5, 7))
        one_line = 'describe("x", () => {\n  it("t", () => { expect(true).toBe(true) });\n  beforeEach(() => {\n    expect(1).toBe(2);\n  });\n});\n'
        self.assertEqual(
            lines(RP.it_span(one_line, "t")), (2, 2)
        )  # G10-03: the hook after a one-line test is not part of it
        self.assertEqual(
            RP.vitest_result(
                {"failed"},
                ["AssertionError: expected 1 to be 2\n    at /x/mcp-server/test/agents.test.ts:4:15"],
                RP.it_span(one_line, "t"),
            )[0],
            "error",
        )
        self.assertIsNone(RP.it_span('it("t", () => {\n  expect(1)', "t"))  # never closes: no span, never a fail
        regex = 'describe("x", () => {\n  it("t", () => { void /"/; });\n  beforeEach(() => {\n    void /"/;\n    expect(1).toBe(2);\n  });\n});\n'
        self.assertEqual(
            lines(RP.it_span(regex, "t")), (2, 2)
        )  # G11-02: a quote inside a regular expression is not a string
        same = 'describe("x", () => {\n  it("t", () => { expect(1).toBe(3); }); beforeEach(() => { expect(1).toBe(2); });\n});\n'
        row = same.split("\n")[1]
        col = lambda k: row.index("expect", k) + 1  # noqa: E731
        stack = lambda c: f"AssertionError: x\n    at /x/mcp-server/test/agents.test.ts:2:{c}"  # noqa: E731
        sp = RP.it_span(same, "t")
        self.assertEqual(RP.vitest_result({"failed"}, [stack(col(0))], sp)[0], "fail")  # inside the test, same line
        self.assertEqual(
            RP.vitest_result({"failed"}, [stack(col(row.index("beforeEach")))], sp)[0], "error"
        )  # G12-02: the hook on that line
        comma = 'describe("x", () => {\n  it("t", (\n    beforeEach(() => { expect(1).toBe(2); }),\n    () => {}\n  ));\n});\n'
        self.assertEqual(
            RP.vitest_result(
                {"failed"}, ["AssertionError: x\n    at /x/mcp-server/test/agents.test.ts:3:24"], RP.it_span(comma, "t")
            )[0],
            "error",
        )  # G13-02: only the callback body is the test
        at = lambda n: f"\n    at /x/mcp-server/test/agents.test.ts:{n}:15"  # noqa: E731
        cases = {
            "AssertionError: expected 1 to be 3" + at(6): "fail",
            "AssertionError: expected 1 to be 2" + at(3): "error",  # the expect in beforeEach
            "AssertionError: expected 1 to be 2": "error",  # no place in the test file at all
            "RangeError: Invalid time value" + at(6): "error",
            "Error: Test timed out in 5000ms." + at(6): "error",
            "Error: beforeEach failed": "error",
            "TypeError: agentId is not a function" + at(6): "error",
        }
        for msg, want in cases.items():
            with self.subTest(msg):
                self.assertEqual(RP.vitest_result({"failed"}, [msg], span)[0], want)
        self.assertEqual(
            RP.vitest_result({"failed", "passed"}, ["AssertionError: x" + at(6), "Error: fixture missing"], span)[0],
            "error",
        )
        self.assertEqual(RP.vitest_result({"failed"}, [], span)[0], "error")
        self.assertEqual(RP.vitest_result({"passed"}, [], span)[0], "pass")


class Attribution(unittest.TestCase):
    """One test per bug that the earlier combined tests only reached after another assertion."""

    def test_trouble_and_rate_limits_never_remove_a_card(self):
        """R1-16: no answer, 429, 500 and 503, in any number in a row, keep the card and never mark it gone."""
        for seq in ([0, 0, 0], [429, 429], [500, 503, 500], [0, 429, 500, 503]):
            with self.subTest(seq=seq):
                s = signals(v1_card(), checked_at="2026-12-01T00:00:00Z")
                for k, st in enumerate(seq):
                    s = SC.merge(
                        s,
                        {
                            "status": st,
                            "attempted_at": f"2026-12-0{k + 2}T00:00:00Z",
                            "sources": [],
                            "mcp": [],
                            "card": None,
                        },
                    )
                    self.assertTrue(s.get("card"))
                    self.assertIsNone(s.get("gone_url"))
                    self.assertEqual(s.get("misses"), 0)

    def test_a_carried_over_day_is_not_an_observation(self):
        """R1-17: read on day 1, not scanned on day 2 (the record is carried over), unreachable on day 3:
        observed on 2 days, reachable on 1."""
        d = tempfile.mkdtemp()
        try:
            AH.update(d, {"h": signals(v1_card(), attempted_at="2026-12-01T03:00:00Z"), "o": other()}, "2026-12-01")
            AH.update(d, {"o": dict(other(), attempted_at="2026-12-02T03:00:00Z")}, "2026-12-02")
            AH.update(
                d,
                {
                    "h": signals(
                        v1_card(),
                        reachable=False,
                        attempted_at="2026-12-03T03:00:00Z",
                        checked_at="2026-12-01T03:00:00Z",
                    ),
                    "o": other(),
                },
                "2026-12-03",
            )
            snaps = [AH.H._read_gz(os.path.join(d, "snapshots", f"2026-12-0{n}.json.gz"))["servers"] for n in (1, 2, 3)]
            self.assertTrue(all("agent.example.com" in s for s in snaps))  # the card is in all three snapshots
            ctx = AH.context(d, "2026-12-03")["agent.example.com"]
            self.assertEqual((ctx["observed"], ctx["reachable_days"]), (2, 1))
        finally:
            shutil.rmtree(d)


class OneTopBar(unittest.TestCase):
    """The agent pages show the same top bar as every other page."""

    def test_agent_pages_have_the_site_bar(self):
        from tools_nav import NAV

        want = [(u, f"{en}|{zh}") for u, en, zh in NAV]
        for html in (
            B.verify_page("../../"),
            B.index_page([], "../", 0),
            B.delegation_page("../../"),
            B.ext_page("../../../../"),
        ):
            i = html.index('<nav id="mainnav"')
            nav = html[i : html.index("</nav>", i)]
            got = [
                (re.sub(r"^(\.\./)+", "", h), re.sub(r"\|+", "|", re.sub(r"<[^>]+>", "|", t)).strip("|"))
                for h, t in re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', nav)
            ]
            self.assertEqual(got, want)
            footer = html.split("<footer")[1].split("</footer>")[0]
            for path in ("mcp/report/", "mcp/early/"):
                self.assertIn(path, footer)
