"""Pre-launch gates, second round: the cases GPT-6.3's review asked for. Signatures for every supported
algorithm against an independent verifier, every odd shape a stored card can have, JCS integer limits, tip
gains, removal on 404 or 410, and a history write stopped at every step."""
import copy, gzip, hashlib, json, os, random, shutil, sys, tempfile, unittest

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
        self.assertEqual(self.check(signed(card, "RS256", key), {"keys": [dict(jwk, kid="k1")]})["status"], "failed")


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
        SC.M.http = lambda url, **kw: (answer, b"")  # noqa: E731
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


def files(d):
    out = {}
    for root, _, fs in os.walk(d):
        for f in fs:
            p = os.path.join(root, f)
            raw = open(p, "rb").read()
            out[os.path.relpath(p, d)] = gzip.decompress(raw) if f.endswith(".gz") else raw
    return out


class Interrupted(unittest.TestCase):
    """A history write stopped after any step is rolled back on the next run, which then writes exactly what
    an uninterrupted run writes. Damage to a finished day is never repaired: it stops the history and the build."""

    def day(self, n, name="A"):
        d = f"2026-12-{n:02d}"
        return {"o": other(), "h": signals(v1_card(name=name), attempted_at=d + "T01:00:00Z", checked_at=d + "T01:00:00Z")}

    def setUp(self):
        self.base = tempfile.mkdtemp()
        for n, name in ((1, "A"), (2, "B"), (3, "B")):
            AH.update(self.base, self.day(n, name), f"2026-12-{n:02d}")
        self.clean = tempfile.mkdtemp()
        shutil.rmtree(self.clean)
        shutil.copytree(self.base, self.clean)
        AH.update(self.clean, self.day(4, "C"), "2026-12-04")
        self.want = files(self.clean)

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)
        shutil.rmtree(self.clean, ignore_errors=True)

    def partial(self, steps):
        d = tempfile.mkdtemp()
        shutil.rmtree(d)
        shutil.copytree(self.base, d)
        for s in steps:
            if s == "snapshot":
                shutil.copy(os.path.join(self.clean, "snapshots", "2026-12-04.json.gz"), os.path.join(d, "snapshots"))
            elif s == "latest":
                shutil.copy(os.path.join(self.clean, "latest.json.gz"), d)
            elif s == "torn_latest":
                open(os.path.join(d, "latest.json.gz"), "wb").write(open(os.path.join(self.clean, "latest.json.gz"), "rb").read()[:20])
            elif s in ("events", "torn_events"):
                new = open(os.path.join(self.clean, "events.jsonl"), "rb").read()[len(open(os.path.join(self.base, "events.jsonl"), "rb").read()):]
                open(os.path.join(d, "events.jsonl"), "ab").write(new if s == "events" else new[: len(new) // 2])
            elif s == "torn_manifest":
                line = open(os.path.join(self.clean, "manifest.jsonl"), "rb").read().splitlines()[-1]
                open(os.path.join(d, "manifest.jsonl"), "ab").write(line[: len(line) // 2])
        return d

    def test_every_stopping_point_recovers_to_the_same_bytes(self):
        cases = [["snapshot"], ["snapshot", "torn_latest"], ["snapshot", "latest"], ["snapshot", "latest", "torn_events"],
                 ["snapshot", "latest", "events"], ["snapshot", "latest", "events", "torn_manifest"]]
        for steps in cases:
            with self.subTest(steps=steps):
                d = self.partial(steps)
                try:
                    AH.update(d, self.day(4, "C"), "2026-12-04")
                    self.assertEqual(AH.H.verify(d), [])
                    self.assertEqual(files(d), self.want)
                finally:
                    shutil.rmtree(d)

    def test_a_changed_finished_day_is_never_repaired(self):
        for target in ("events", "broken_events", "snapshot", "manifest", "manifest_field"):
            with self.subTest(target=target):
                d = self.partial([])
                try:
                    if target == "events":
                        p = os.path.join(d, "events.jsonl")
                        lines = open(p, "rb").read().splitlines()
                        lines[0] = lines[0][:-1] + b',"x":1}'
                        open(p, "wb").write(b"\n".join(lines) + b"\n")
                    elif target == "broken_events":
                        p = os.path.join(d, "events.jsonl")
                        lines = open(p, "rb").read().splitlines()
                        lines[0] = lines[0][:5]
                        open(p, "wb").write(b"\n".join(lines) + b"\n")
                    elif target == "manifest_field":
                        p = os.path.join(d, "manifest.jsonl")
                        lines = open(p, "rb").read().splitlines()
                        lines[0] = b'{"date": "2026-12-01"}'
                        open(p, "wb").write(b"\n".join(lines) + b"\n")
                    elif target == "snapshot":
                        p = os.path.join(d, "snapshots", "2026-12-02.json.gz")
                        AH.H._write_gz(p, gzip.decompress(open(p, "rb").read()).replace(b'"B"', b'"Z"'))
                    else:
                        p = os.path.join(d, "manifest.jsonl")
                        lines = open(p, "rb").read().splitlines()
                        lines[0] = lines[0][:10]
                        open(p, "wb").write(b"\n".join(lines) + b"\n")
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
        d = self.partial([])
        try:
            AH.update(d, self.day(4, "C"), "2026-12-04")
            self.assertEqual(files(d), self.want)
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
