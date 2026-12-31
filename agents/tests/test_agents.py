import base64, gzip, json, os, shutil, sys, tempfile, time, unittest, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(1, os.path.join(HERE, "..", "..", "mcp-score"))
import agent_card as A  # noqa: E402
import agent_score as S  # noqa: E402
import agent_history as AH  # noqa: E402
import claims as C  # noqa: E402
import agent_scan as SC  # noqa: E402
import agent_build as B  # noqa: E402

from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, ed25519  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature  # noqa: E402

REG = C.registrable


def v1_card(**kw):
    c = {
        "name": "Example Agent",
        "description": "Answers questions about weather.",
        "supportedInterfaces": [
            {"url": "https://agent.example.com/a2a/v1", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}
        ],
        "provider": {"organization": "Example Inc", "url": "https://example.com"},
        "version": "1.0.0",
        "documentationUrl": "https://example.com/docs",
        "capabilities": {"streaming": False, "pushNotifications": False, "extensions": []},
        "securitySchemes": {"bearer": {"httpAuthSecurityScheme": {"scheme": "Bearer"}}},
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "skills": [{"id": "wx", "name": "Weather", "description": "Forecasts", "tags": ["weather"]}],
    }
    c.update(kw)
    return c


def ec_jwk(key, kid="k1"):
    n = key.public_key().public_numbers()
    return {
        "kty": "EC",
        "crv": "P-256",
        "kid": kid,
        "x": A.b64e(n.x.to_bytes(32, "big")),
        "y": A.b64e(n.y.to_bytes(32, "big")),
    }


def sign(card, key, jku="https://example.com/jwks.json", kid="k1", strip=True):
    prot = A.b64e(json.dumps({"alg": "ES256", "typ": "JOSE", "kid": kid, "jku": jku}).encode())
    body = {k: v for k, v in card.items() if k != "signatures"}
    payload = A.jcs(A._strip_defaults(body) if strip else body).encode()
    der = key.sign((prot + "." + A.b64e(payload)).encode(), ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    return dict(
        card, signatures=[{"protected": prot, "signature": A.b64e(r.to_bytes(32, "big") + s.to_bytes(32, "big"))}]
    )


CARD = "https://agent.example.com/.well-known/agent-card.json"


def signals(card, **kw):
    s = {
        "host": "agent.example.com",
        "url": "https://agent.example.com/.well-known/agent-card.json",
        "id": "agent.example.com",
        "card": card,
        "docs": True,
        "security_txt": "https://agent.example.com/.well-known/security.txt",
        "jwks": {},
        "claims": {},
        "reachable": True,
        "checked_at": "2026-12-17T00:00:00Z",
    }
    if "attempted_at" in kw and "checked_at" not in kw and kw.get("reachable", True):
        s["checked_at"] = kw["attempted_at"]  # a card that was read: its reading is that attempt
    s.update(kw)
    return s


def gone(url=CARD, at="2026-12-31T00:00:00Z", target="agent.example.com", first=None):
    """What agent_scan.merge writes when a card was not found twice in a row: the evidence a removal needs
    (the first miss an hour before this one unless given)."""
    import datetime as _dt

    first = first or (_dt.datetime.strptime(at, "%Y-%m-%dT%H:%M:%SZ") - _dt.timedelta(hours=1)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    return {
        "target": target,
        "status": 404,
        "attempted_at": at,
        "sources": [],
        "mcp": [],
        "gone_url": url,
        "first_miss_at": first,
    }


def other():
    return signals(
        v1_card(name="Other"),
        host="o.example.org",
        id="o.example.org",
        url="https://o.example.org/.well-known/agent-card.json",
    )


class Canonical(unittest.TestCase):
    def test_rfc8785_examples(self):
        self.assertEqual(A.jcs({"b": 1, "a": [True, None, "x"]}), '{"a":[true,null,"x"],"b":1}')
        self.assertEqual(A.jcs(1.0), "1")
        self.assertEqual(A.jcs(1e21), "1e+21")
        self.assertEqual(A.jcs(0.000001), "0.000001")
        self.assertEqual(A.jcs('\u2028\n"'), '"\u2028\\n\\""')
        # keys sort by UTF-16 code units: U+FFFD sorts after an astral character's surrogate pair
        self.assertEqual(A.jcs({"\ufffd": 1, "\U0001f600": 2}), '{"\U0001f600":2,"\ufffd":1}')

    def test_spec_example(self):
        """The canonical payload printed in A2A v1.0 section 8.4.1."""
        card = {
            "name": "Example Agent",
            "description": "An example agent that echoes messages.",
            "supportedInterfaces": [
                {"url": "https://example.com/a2a/v1", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}
            ],
            "version": "1.0.0",
            "capabilities": {"streaming": False, "pushNotifications": False, "extensions": []},
            "defaultInputModes": ["text/plain"],
            "defaultOutputModes": ["text/plain"],
            "skills": [{"id": "echo", "name": "Echo", "description": "Echoes the input.", "tags": ["echo"]}],
        }
        want = '{"capabilities":{"pushNotifications":false,"streaming":false},"defaultInputModes":["text/plain"],"defaultOutputModes":["text/plain"],"description":"An example agent that echoes messages.","name":"Example Agent","skills":[{"description":"Echoes the input.","id":"echo","name":"Echo","tags":["echo"]}],"supportedInterfaces":[{"protocolBinding":"JSONRPC","protocolVersion":"1.0","url":"https://example.com/a2a/v1"}],"version":"1.0.0"}'
        self.assertIn(want.encode(), A.payloads(card))


class Signatures(unittest.TestCase):
    def setUp(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.jwks = {"https://example.com/jwks.json": {"keys": [ec_jwk(self.key)]}}

    def test_verified(self):
        v = A.verify(sign(v1_card(), self.key), "agent.example.com", self.jwks, REG)
        self.assertEqual(v["status"], "verified")
        self.assertEqual(v["keys"], [A.thumbprint(ec_jwk(self.key))])

    def test_signed_as_served_also_verifies(self):
        self.assertEqual(
            A.verify(sign(v1_card(), self.key, strip=False), "agent.example.com", self.jwks, REG)["status"], "verified"
        )

    def test_tampered_card_fails(self):
        c = sign(v1_card(), self.key)
        c["name"] = "Other"
        self.assertEqual(A.verify(c, "agent.example.com", self.jwks, REG)["status"], "failed")

    def test_key_from_another_site_never_counts(self):
        jku = "https://attacker.example.net/jwks.json"
        c = sign(v1_card(), self.key, jku=jku)
        v = A.verify(c, "agent.example.com", {jku: {"keys": [ec_jwk(self.key)]}}, REG)
        self.assertEqual(v["status"], "failed")
        self.assertIn("own site", v["detail"])

    def test_wrong_kid_and_unreachable_keys(self):
        self.assertEqual(
            A.verify(sign(v1_card(), self.key, kid="nope"), "agent.example.com", self.jwks, REG)["status"], "failed"
        )
        self.assertEqual(
            A.verify(sign(v1_card(), self.key), "agent.example.com", {"https://example.com/jwks.json": "unknown"}, REG)[
                "status"
            ],
            "unverifiable",
        )

    def test_unsigned_and_garbage(self):
        self.assertEqual(A.verify(v1_card(), "agent.example.com", {}, REG)["status"], "unsigned")
        self.assertEqual(
            A.verify(v1_card(signatures=[{"protected": "!!", "signature": "x"}]), "agent.example.com", {}, REG)[
                "status"
            ],
            "failed",
        )

    def test_ed25519(self):
        k = ed25519.Ed25519PrivateKey.generate()
        pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        jwk = {"kty": "OKP", "crv": "Ed25519", "kid": "e", "x": A.b64e(pub)}
        prot = A.b64e(json.dumps({"alg": "EdDSA", "kid": "e", "jku": "https://example.com/k.json"}).encode())
        c = v1_card()
        sig = k.sign((prot + "." + A.b64e(A.payloads(c)[0])).encode())
        c["signatures"] = [{"protected": prot, "signature": A.b64e(sig)}]
        self.assertEqual(
            A.verify(c, "agent.example.com", {"https://example.com/k.json": {"keys": [jwk]}}, REG)["status"], "verified"
        )


class Ids(unittest.TestCase):
    def test_agent_id_shared_vectors(self):
        """Same cases as mcp-server/test/agents.test.ts: both sides must agree on every id."""
        for url, want in json.load(open(os.path.join(HERE, "id_vectors.json"), encoding="utf-8")):
            self.assertEqual(A.agent_id(url), want, url)

    def test_legacy_card(self):
        c = {
            "name": "Old",
            "description": "d",
            "url": "https://x.com/a2a",
            "version": "1",
            "protocolVersion": "0.3.0",
            "capabilities": {},
            "defaultInputModes": ["text"],
            "defaultOutputModes": ["text"],
            "skills": [{"id": "a", "name": "A", "description": "d", "tags": []}],
        }
        self.assertEqual(A.schema(c), ("0.x", []))
        self.assertEqual(A.interfaces(c), [("https://x.com/a2a", "JSONRPC", "0.3.0")])

    def test_missing_fields_listed(self):
        ver, miss = A.schema({"name": "x", "supportedInterfaces": [{"url": "https://x"}]})
        self.assertIsNone(ver)
        self.assertIn("description", miss)
        self.assertIn("supportedInterfaces[0]", miss)


class Scoring(unittest.TestCase):
    def setUp(self):
        self.key = ec.generate_private_key(ec.SECP256R1())

    def full(self, **kw):
        c = sign(v1_card(), self.key)
        return signals(
            c,
            jwks={"https://example.com/jwks.json": {"keys": [ec_jwk(self.key)]}},
            claims={
                "https://agent.example.com/.well-known/synthfide.json": None,
                "https://example.com/.well-known/synthfide.json": {
                    "agents": [CARD],
                    "payees": [{"network": "eip155:8453", "address": "0xAbCdEf0000000000000000000000000000000001"}],
                },
            },
            **kw,
        )

    def test_full_marks(self):
        r = S.evaluate(self.full(), REG)
        self.assertEqual(r["score"], 100, r["status"])
        self.assertEqual(r["payees"], ["eip155:8453|0xabcdef0000000000000000000000000000000001"])

    def test_unknown_never_counts_against(self):
        r = S.evaluate(self.full(docs="unknown"), REG)
        self.assertEqual(r["status"]["docs"], S.U)
        self.assertEqual(r["score"], 99)  # 100 is shown only when every applicable check is verified
        self.assertEqual(r["pending"], 8)

    def test_bare_card(self):
        r = S.evaluate(signals({"name": "x", "url": "http://x.com"}, docs=None, security_txt=None), REG)
        self.assertEqual(r["score"], 11)  # only "card served over https" passes (10 of 94: provider_site is n/a)
        self.assertTrue(any(t["id"] == "signature" for t in r["tips"]))

    def test_payees_only_from_a_claim_that_lists_the_card(self):
        s = self.full()
        s["claims"]["https://example.com/.well-known/synthfide.json"]["agents"] = [
            "agent.example.com"
        ]  # an id is not the card URL
        r = S.evaluate(s, REG)
        self.assertEqual(r["status"]["domain_claim"], S.FAIL)
        self.assertEqual(r["payees"], [])

    def test_provider_elsewhere(self):
        r = S.evaluate(signals(v1_card(provider={"organization": "X", "url": "https://other.org"})), REG)
        self.assertEqual(r["status"]["provider_site"], S.FAIL)

    def test_no_provider_website_is_not_applicable(self):
        for prov in ({"organization": "X"}, {"organization": "X", "url": "http://example.com"}, None):
            card = v1_card(provider=prov) if prov else {k: v for k, v in v1_card().items() if k != "provider"}
            r = S.evaluate(signals(card), REG)
            self.assertEqual(r["status"]["provider_site"], S.NA, prov)
            self.assertNotIn("provider_site", [t["id"] for t in r["tips"]])


class History(unittest.TestCase):
    def test_chain_and_events(self):
        d = tempfile.mkdtemp()
        try:
            key = ec.generate_private_key(ec.SECP256R1())
            s = signals(v1_card(), attempted_at="2026-12-01T03:00:00Z")
            AH.update(d, {"h": s}, "2026-12-01")
            s2 = signals(
                v1_card(name="Renamed"),
                reachable=False,
                attempted_at="2026-12-02T03:00:00Z",
                checked_at="2026-12-01T03:00:00Z",
            )
            AH.update(d, {"h": s2}, "2026-12-02")
            self.assertEqual(AH.update(d, {"h": s2}, "2026-12-02"), {"date": "2026-12-02", "skipped": True})
            AH.update(d, {"o": other()}, "2026-12-03")  # no reading of this card today: no removal
            self.assertEqual(AH.H.verify(d), [])
            self.assertNotIn("card_removed", [json.loads(l)["type"] for l in open(os.path.join(d, "events.jsonl"))])
            shutil.rmtree(d)
            d = tempfile.mkdtemp()
            AH.update(d, {"h": s}, "2026-12-01")
            AH.update(d, {"h": s2}, "2026-12-02")
            AH.update(d, {"o": other(), "h": gone(at="2026-12-03T03:00:00Z")}, "2026-12-03")
            self.assertEqual(AH.H.verify(d), [])
            ev = [
                json.loads(l)["type"]
                for l in open(os.path.join(d, "events.jsonl"))
                if json.loads(l)["agent"] == "agent.example.com"
            ]
            self.assertEqual(ev, ["first_seen", "name_changed", "unreachable", "card_removed"])
            with self.assertRaises(SystemExit):  # an empty scan is never written
                AH.update(d, {}, "2026-12-04")
            ctx = AH.context(d, "2026-12-03")["agent.example.com"]
            self.assertEqual(ctx["first_seen"], "2026-12-01")
            self.assertEqual(ctx["last_change"], {"name": "2026-12-02"})
            self.assertEqual((ctx["observed"], ctx["reachable_days"]), (2, 1))
            p = os.path.join(d, "snapshots", "2026-12-01.json.gz")
            with gzip.open(p, "rb") as f:
                body = f.read().replace(b"Example", b"Exemple")
            AH.H._write_gz(p, body)
            self.assertTrue(any("hash differs" in b for b in AH.H.verify(d)))
        finally:
            shutil.rmtree(d)


class Discovery(unittest.TestCase):
    def test_hosts_from_registry_and_seeds(self):
        reg = [
            {
                "server": {
                    "name": "com.example/mcp",
                    "remotes": [{"url": "https://mcp.example.com/sse"}],
                    "websiteUrl": "https://docs.example.com",
                }
            },
            {"server": {"name": "io.github.someone/x", "remotes": [{"url": "https://raw.githubusercontent.com/a"}]}},
        ]
        h = SC.hosts_from(
            reg,
            "# comment\nagents.example.org\nhttps://x.example.net/card.json  # mine\nhttps://x.example.net/b.json\nhttps://x.example.net/c.json?q=1\n",
        )
        self.assertEqual(
            sorted(h),
            [
                "agents.example.org",
                "docs.example.com",
                "example.com",
                "https://x.example.net/b.json",
                "https://x.example.net/card.json",
                "mcp.example.com",
            ],
        )  # every seeded card is its own target
        self.assertEqual(h["example.com"]["mcp"], ["com.example/mcp"])

    def fake(self, table):
        seen = []

        def f(url, **kw):
            seen.append(url)
            return table.get(url, (404, b""))

        return f, seen

    def test_fetch_card_tries_new_then_old_well_known_path(self):
        old = (200, json.dumps({"name": "Old", "url": "https://a.example.com/a2a"}).encode())
        f, seen = self.fake({"https://a.example.com/.well-known/agent.json": old})
        real, SC.M.http = SC.M.http, f
        try:
            url, st, card = SC.fetch_card("a.example.com")
            self.assertEqual((url, st, card["name"]), ("https://a.example.com/.well-known/agent.json", 200, "Old"))
            self.assertEqual(
                seen,
                ["https://a.example.com/.well-known/agent-card.json", "https://a.example.com/.well-known/agent.json"],
            )
            SC.M.http = lambda url, **kw: (200, b"<html>not json</html>")
            self.assertEqual(
                SC.fetch_card("a.example.com"), (None, 422, None)
            )  # a 200 that is not a card: never "gone"
            SC.M.http = lambda url, **kw: (404, b"")
            self.assertEqual(SC.fetch_card("a.example.com"), (None, 404, None))
            for code in (403,):
                SC.M.http = lambda url, code=code, **kw: (code, b"")
                self.assertEqual(SC.fetch_card("a.example.com"), (None, 0, None))
            for code in (
                0,
                429,
                500,
                503,
            ):  # network trouble, rate limits and server errors are unknown, never "no card"
                SC.M.http = lambda url, code=code, **kw: (code, b"")
                self.assertEqual(SC.fetch_card("a.example.com"), (None, 0, None))
            f, seen = self.fake({})
            SC.M.http = f
            SC.fetch_card("https://a.example.com/x/card.json")
            self.assertEqual(seen, ["https://a.example.com/x/card.json"])  # an exact card URL is the only place read
        finally:
            SC.M.http = real

    def test_card_kept_through_trouble_and_first_miss(self):
        good = {
            "target": "a.example.com",
            "card": {"name": "A"},
            "status": 200,
            "checked_at": "2026-12-01T00:00:00Z",
            "sources": [],
            "mcp": [],
        }
        blip = {
            "target": "a.example.com",
            "status": 0,
            "attempted_at": "2026-12-02T00:00:00Z",
            "sources": [],
            "mcp": [],
        }
        k = SC.merge(good, blip)
        self.assertEqual(
            (k["card"], k["reachable"], k["misses"], k["checked_at"]), ({"name": "A"}, False, 0, "2026-12-01T00:00:00Z")
        )
        miss = dict(blip, status=404)
        k = SC.merge(k, miss)
        self.assertEqual((bool(k.get("card")), k["misses"]), (True, 1))
        self.assertNotIn("card", SC.merge(k, miss))  # removed only after a second miss in a row

    def test_changed_seed_inputs_are_rechecked_at_once(self):
        info = {"sources": ["mcp_registry"], "mcp": []}
        prev = {
            "status": 404,
            "attempted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "inputs": SC.fingerprint(info),
        }
        self.assertIsNone(SC.due(prev, info, time.time()))
        self.assertEqual(SC.due(prev, {"sources": ["mcp_registry", "seed"], "mcp": []}, time.time()), (0, ""))

    def test_claim_files_never_follow_redirects(self):
        self.assertIsNone(
            SC._NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://elsewhere.example/x")
        )

    def test_strange_cards_are_refused_not_crashing(self):
        for doc in (
            {"name": "E", "skills": 1},
            {"name": "E", "url": "https://x", "provider": {"organization": ["E"]}},
            {"name": "E", "url": "https://x", "signatures": 123},
            {"name": "E", "skills": [1]},
            {"name": "", "url": "https://x"},
            {"name": "E", "supportedInterfaces": [{"url": 5}]},
        ):
            self.assertIsNotNone(A.card_problem(doc), doc)
        self.assertIsNone(A.card_problem(v1_card()))
        r = S.evaluate(
            signals({"name": "E", "url": "https://[", "skills": []}), REG
        )  # unparseable URL: a failed check, not a crash
        self.assertEqual(r["status"]["https"], S.FAIL)

    def test_private_addresses_refused(self):
        self.assertEqual(SC.M.http("https://127.0.0.1/.well-known/agent-card.json"), (403, b""))
        self.assertEqual(SC.M.http("http://example.com/x"), (403, b""))


class Review2(unittest.TestCase):
    """Regression tests: each pins a fixed problem."""

    def setUp(self):
        self.key = ec.generate_private_key(ec.SECP256R1())

    def claim_sig(self, doc):
        return signals(v1_card(), claims={"https://example.com/.well-known/synthfide.json": doc})

    def test_payees_belong_to_one_agent(self):
        a = {"network": "eip155:8453", "address": "0x" + "a" * 40}
        b = {"network": "eip155:8453", "address": "0x" + "b" * 40}
        both = {"agents": [CARD, "https://example.com/other.json"], "payees": [a, b]}
        self.assertEqual(S.evaluate(self.claim_sig(both), REG)["payees"], [])  # shared list: not this agent's
        own = {"agents": [{"url": CARD, "payees": [a]}, {"url": "https://example.com/other.json", "payees": [b]}]}
        self.assertEqual(S.evaluate(self.claim_sig(own), REG)["payees"], ["eip155:8453|0x" + "a" * 40])
        one = {"agents": [CARD], "payees": [a]}
        self.assertEqual(S.evaluate(self.claim_sig(one), REG)["payees"], ["eip155:8453|0x" + "a" * 40])

    def test_payee_format(self):
        self.assertEqual(
            S.payee_key({"network": "eip155:8453", "address": "0x" + "A" * 40}), "eip155:8453|0x" + "a" * 40
        )
        for bad in (
            {"network": "eip155:8453", "address": "abc|x"},
            {"network": "8453", "address": "0x" + "a" * 40},
            {"network": "eip155:8453", "address": "0x123"},
            {"network": ["eip155:1"], "address": "0x" + "a" * 40},
        ):
            self.assertIsNone(S.payee_key(bad), bad)
        self.assertEqual(
            S.payee_key(
                {
                    "network": "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp",
                    "address": "7S3P4HxJpyyigGzodYwHtCxZyUQe9JiBMHyRWXArAaKv",
                }
            ),
            "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp|7S3P4HxJpyyigGzodYwHtCxZyUQe9JiBMHyRWXArAaKv",
        )  # case kept outside EVM
        r = S.evaluate(self.claim_sig({"agents": [CARD], "payees": [{"network": "eip155:1", "address": "nope"}]}), REG)
        self.assertIsNone(r["payees"])  # a list we cannot verify is "unknown", never a partial list

    def test_jws_alg_and_key_must_agree(self):
        k384 = ec.generate_private_key(ec.SECP384R1())
        n = k384.public_key().public_numbers()
        jwk = {
            "kty": "EC",
            "crv": "P-384",
            "kid": "k1",
            "x": A.b64e(n.x.to_bytes(48, "big")),
            "y": A.b64e(n.y.to_bytes(48, "big")),
        }
        prot = A.b64e(json.dumps({"alg": "ES256", "kid": "k1", "jku": "https://example.com/jwks.json"}).encode())
        c = v1_card()
        der = k384.sign((prot + "." + A.b64e(A.payloads(c)[0])).encode(), ec.ECDSA(hashes.SHA256()))
        r, s = decode_dss_signature(der)
        c["signatures"] = [{"protected": prot, "signature": A.b64e(r.to_bytes(48, "big") + s.to_bytes(48, "big"))}]
        self.assertEqual(
            A.verify(c, "agent.example.com", {"https://example.com/jwks.json": {"keys": [jwk]}}, REG)["status"],
            "failed",
        )
        good = sign(v1_card(), self.key)
        for extra in ({"use": "enc"}, {"key_ops": ["encrypt"]}, {"alg": "ES384"}):
            self.assertEqual(
                A.verify(
                    good,
                    "agent.example.com",
                    {"https://example.com/jwks.json": {"keys": [dict(ec_jwk(self.key), **extra)]}},
                    REG,
                )["status"],
                "failed",
                extra,
            )
        dup = {
            "https://example.com/jwks.json": {
                "keys": [ec_jwk(self.key), ec_jwk(ec.generate_private_key(ec.SECP256R1()))]
            }
        }
        self.assertEqual(
            A.verify(good, "agent.example.com", dup, REG)["status"], "failed"
        )  # two keys, one kid: refused

    def test_unknown_header_parameters_refused(self):
        prot = A.b64e(
            json.dumps({"alg": "ES256", "kid": "k1", "jku": "https://example.com/jwks.json", "crit": ["exp"]}).encode()
        )
        c = v1_card(signatures=[{"protected": prot, "signature": A.b64e(b"x" * 64)}])
        self.assertIn("unsupported", A.verify(c, "agent.example.com", {}, REG)["detail"])

    def test_numbers_are_read_as_doubles(self):
        """RFC 8785: every number is an IEEE 754 double, written the way JavaScript writes it."""
        for v, want in [
            (2**60, "1152921504606847000"),
            (1000000000000000100, "1000000000000000100"),
            (1000000000000000128.0, "1000000000000000100"),
            (1e20, "100000000000000000000"),
            (1e-7, "1e-7"),
            (123456789012345680000.0, "123456789012345680000"),
            (-0.0, "0"),
        ]:
            self.assertEqual(A.jcs(v), want)
        with self.assertRaises(ValueError):
            A.jcs(float("nan"))

    def test_same_site_needs_real_hosts(self):
        self.assertFalse(A.same_site("", "", REG))
        self.assertFalse(A.same_site("127.0.0.1", "127.0.0.1", REG))
        self.assertTrue(A.same_site("keys.example.com", "agent.example.com", REG))
        self.assertFalse(A.same_site("a.vercel.app", "b.vercel.app", REG))

    def test_reappearing_agent_is_compared_with_its_last_record(self):
        d = tempfile.mkdtemp()
        try:
            a = {"network": "eip155:8453", "address": "0x" + "a" * 40}
            b = {"network": "eip155:8453", "address": "0x" + "b" * 40}
            s1 = signals(
                v1_card(),
                claims={"https://example.com/.well-known/synthfide.json": {"agents": [CARD], "payees": [a]}},
                attempted_at="2026-12-01T01:00:00Z",
            )
            AH.update(d, {"h": s1}, "2026-12-01")
            AH.update(d, {"o": other(), "h": gone(at="2026-12-02T01:00:00Z")}, "2026-12-02")
            s3 = signals(
                v1_card(),
                claims={"https://example.com/.well-known/synthfide.json": {"agents": [CARD], "payees": [b]}},
                attempted_at="2026-12-03T01:00:00Z",
            )
            AH.update(d, {"h": s3, "o": other()}, "2026-12-03")
            types = [
                json.loads(l)["type"]
                for l in open(os.path.join(d, "events.jsonl"))
                if json.loads(l)["agent"] == "agent.example.com"
            ]
            self.assertEqual(types, ["first_seen", "card_removed", "reappeared", "payees_changed"])
            ctx = AH.context(d, "2026-12-03")["agent.example.com"]
            self.assertEqual(
                (ctx["first_seen"], ctx["current_since"], ctx["last_change"]["payees"]),
                ("2026-12-01", "2026-12-03", "2026-12-03"),
            )
        finally:
            shutil.rmtree(d)

    def test_undetermined_values_are_not_changes(self):
        p = {"payees": ["x"], "signing_keys": ["k"], "domain_claim": True}
        c = {"payees": None, "signing_keys": None, "domain_claim": None}
        self.assertEqual(AH.diff({"a": p}, {"a": c}, "2026-12-01"), [])

    def test_broken_history_is_never_extended(self):
        d = tempfile.mkdtemp()
        try:
            AH.update(d, {"h": signals(v1_card())}, "2026-12-01")
            with open(os.path.join(d, "events.jsonl"), "a") as f:
                f.write(json.dumps({"date": "2026-12-01", "agent": "x", "type": "first_seen"}) + "\n")
            with self.assertRaises(SystemExit):
                AH.update(d, {"h": signals(v1_card())}, "2026-12-02")
        finally:
            shutil.rmtree(d)


class Build(unittest.TestCase):
    def test_change_not_yet_in_history_is_dated_today(self):
        idr = {"payees": ["eip155:1|0xb"], "name": "A", "signing_keys": None}
        last = {"payees": ["eip155:1|0xa"], "name": "A", "signing_keys": ["k"]}
        self.assertEqual(B.unrecorded(idr, last, "2026-12-17"), {"payees": "2026-12-17"})
        self.assertEqual(B.unrecorded(idr, None, "2026-12-17"), {})

    def test_profile_exposes_current_since_and_unrecorded_changes(self):
        s = signals(v1_card())
        p = B.profile(
            s,
            {"first_seen": "2026-01-01", "current_since": "2026-12-01", "last_change": {}},
            C.registrable,
            {"name": "Old name"},
            "2026-12-17",
        )
        self.assertEqual(p["continuity"]["current_since"], "2026-12-01")
        self.assertEqual(p["continuity"]["last_change"].get("name"), "2026-12-17")

    def test_page_escapes_canonical(self):
        html = B.page("t", "d", "", "../", 'https://synthfide.com/agents/a/x"><script>/')
        self.assertNotIn('"><script>', html)

    def test_removal_needs_two_404s_in_a_row(self):
        """Counterexample found in the pre-launch review: 404, timeout, 404 removed the card."""
        good = {
            "target": "a.example.com",
            "card": {"name": "A"},
            "status": 200,
            "checked_at": "2026-12-01T00:00:00Z",
            "sources": [],
            "mcp": [],
        }
        k = good
        for st in (404, 0, 404, 422, 404, 0):
            k = SC.merge(
                k,
                {
                    "target": "a.example.com",
                    "status": st,
                    "attempted_at": "2026-12-02T00:00:00Z",
                    "sources": [],
                    "mcp": [],
                },
            )
            self.assertTrue(k.get("card"), st)
        miss = {
            "target": "a.example.com",
            "status": 404,
            "attempted_at": "2026-12-03T00:00:00Z",
            "sources": [],
            "mcp": [],
        }
        self.assertFalse(SC.merge(SC.merge(k, miss), miss).get("card"))


class Review3(unittest.TestCase):
    def setUp(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.jwks = {"https://example.com/jwks.json": {"keys": [ec_jwk(self.key)]}}

    def test_one_record_per_id(self):
        a = signals(v1_card(), url="https://x.com/.well-known/agent.json", id="x.com")
        b = signals(v1_card(), url="https://x.com/.well-known/agent-card.json", id="x.com")
        self.assertEqual(A.by_id({"1": a, "2": b})["x.com"]["url"], b["url"])
        c = signals(v1_card(), url="https://x.com/p.json", id="x.com/p")
        d = signals(v1_card(), url="https://x.com/q.json", id="x.com/p")  # a stored id is never trusted
        self.assertEqual(sorted(A.by_id({"1": c, "2": d})), ["x.com/p", "x.com/q"])

    def test_duplicate_json_keys_refused(self):
        with self.assertRaises(ValueError):
            A.loads('{"name": "A", "name": "B"}')

    def test_key_ops_must_be_a_list_with_verify(self):
        self.assertFalse(A.key_fits("ES256", dict(ec_jwk(self.key), key_ops="verify")))
        self.assertTrue(A.key_fits("ES256", dict(ec_jwk(self.key), key_ops=["verify"])))

    def test_repeated_kid_anywhere_in_the_set_is_ambiguous(self):
        other = ec.generate_private_key(ec.SECP256R1())
        filler = [ec_jwk(ec.generate_private_key(ec.SECP256R1()), kid=f"f{i}") for i in range(25)]
        jwks = {"https://example.com/jwks.json": {"keys": [ec_jwk(self.key)] + filler + [ec_jwk(other)]}}
        v = A.verify(sign(v1_card(), self.key), "agent.example.com", jwks, REG)
        self.assertEqual(v["status"], "failed")
        self.assertIn("ambiguous", v["detail"])

    def test_non_string_header_values_refused(self):
        prot = A.b64e(json.dumps({"alg": "ES256", "kid": ["k1"], "jku": "https://example.com/jwks.json"}).encode())
        c = v1_card(signatures=[{"protected": prot, "signature": "AA"}])
        self.assertEqual(A.verify(c, "agent.example.com", self.jwks, REG)["status"], "failed")

    def test_lone_surrogate_cannot_be_canonical(self):
        with self.assertRaises(ValueError):
            A.jcs("\ud800")

    def test_forbidden_and_invalid_are_not_removal(self):
        good = {
            "target": "a.example.com",
            "card": {"name": "A"},
            "status": 200,
            "checked_at": "2026-12-01T00:00:00Z",
            "sources": [],
            "mcp": [],
        }
        k = good
        for _ in range(3):
            k = SC.merge(
                k,
                {
                    "target": "a.example.com",
                    "status": 422,
                    "attempted_at": "2026-12-02T00:00:00Z",
                    "sources": [],
                    "mcp": [],
                },
            )
        self.assertTrue(k.get("card"))

    def test_unknown_then_new_value_is_a_change(self):
        d = tempfile.mkdtemp()
        try:
            a = {"network": "eip155:1", "address": "0x" + "a" * 40}
            b = {"network": "eip155:1", "address": "0x" + "b" * 40}
            claim = lambda p: {"https://example.com/.well-known/synthfide.json": {"agents": [CARD], "payees": [p]}}  # noqa: E731
            AH.update(d, {"h": signals(v1_card(), claims=claim(a))}, "2026-12-01")
            AH.update(
                d,
                {"h": signals(v1_card(), claims={"https://example.com/.well-known/synthfide.json": "unknown"})},
                "2026-12-02",
            )
            AH.update(d, {"h": signals(v1_card(), claims=claim(b))}, "2026-12-03")
            types = [json.loads(l)["type"] for l in open(os.path.join(d, "events.jsonl"))]
            self.assertIn("payees_changed", types)
        finally:
            shutil.rmtree(d)

    def test_mass_disappearance_never_written(self):
        d = tempfile.mkdtemp()
        try:
            many = {
                str(i): signals(
                    v1_card(), id=f"a{i}.example.com", url=f"https://a{i}.example.com/.well-known/agent-card.json"
                )
                for i in range(20)
            }
            AH.update(d, many, "2026-12-01")
            with self.assertRaises(SystemExit):
                AH.update(
                    d,
                    dict(
                        {"0": many["0"]},
                        **{
                            str(i): gone(
                                f"https://a{i}.example.com/.well-known/agent-card.json", target=f"a{i}.example.com"
                            )
                            for i in range(1, 20)
                        },
                    ),
                    "2026-12-02",
                )
        finally:
            shutil.rmtree(d)

    def test_same_day_reappearance_is_new_again(self):
        removed = {"name": "Example Agent", "payees": ["eip155:1|0x" + "a" * 40]}
        p = B.profile(
            signals(v1_card()),
            {"first_seen": "2026-01-01", "current_since": "2026-01-01", "last_change": {}},
            C.registrable,
            None,
            "2026-12-17",
            removed,
        )
        self.assertEqual(p["continuity"]["current_since"], "2026-12-17")
        self.assertEqual(p["continuity"]["last_change"]["reappeared"], "2026-12-17")


class Review4(unittest.TestCase):
    def test_reappeared_then_unknown_keeps_the_last_known_value(self):
        d = tempfile.mkdtemp()
        try:
            a = {"network": "eip155:1", "address": "0x" + "a" * 40}
            b = {"network": "eip155:1", "address": "0x" + "b" * 40}
            cl = lambda x: {"https://example.com/.well-known/synthfide.json": x}  # noqa: E731
            AH.update(
                d, {"h": signals(v1_card(), claims=cl({"agents": [CARD], "payees": [a]})), "o": other()}, "2026-12-01"
            )
            AH.update(d, {"o": other()}, "2026-12-02")
            AH.update(d, {"h": signals(v1_card(), claims=cl("unknown")), "o": other()}, "2026-12-03")
            AH.update(
                d, {"h": signals(v1_card(), claims=cl({"agents": [CARD], "payees": [b]})), "o": other()}, "2026-12-04"
            )
            ev = [json.loads(l) for l in open(os.path.join(d, "events.jsonl"))]
            self.assertIn(("2026-12-04", "payees_changed"), [(e["date"], e["type"]) for e in ev])
        finally:
            shutil.rmtree(d)

    def test_explicit_null_payees_are_unknown_left_out_are_none(self):
        s = signals(
            v1_card(),
            claims={"https://example.com/.well-known/synthfide.json": {"agents": [{"url": CARD, "payees": None}]}},
        )
        self.assertIsNone(S.claim(s)[2])
        s = signals(v1_card(), claims={"https://example.com/.well-known/synthfide.json": {"agents": [CARD]}})
        self.assertEqual(S.claim(s)[2], [])
        s = signals(
            v1_card(), claims={"https://example.com/.well-known/synthfide.json": {"agents": [CARD], "payees": None}}
        )
        self.assertIsNone(S.claim(s)[2])

    def test_missing_reachability_stays_unknown(self):
        s = signals(v1_card())
        del s["reachable"]
        p = B.profile(s, {}, C.registrable, None, "2026-12-17")
        self.assertIsNone(p["reliability"]["reachable"])
        self.assertIsNone(AH.snapshot({"h": s})["agent.example.com"]["reachable"])

    def test_card_address_change_is_recorded(self):
        p = {"url": "https://x.com/.well-known/agent.json", "name": "A"}
        c = {"url": "https://x.com/.well-known/agent-card.json", "name": "A"}
        self.assertEqual(
            [e["type"] for e in AH.diff({"x.com": p}, {"x.com": dict(c, name="B")}, "2026-12-01")], ["url_changed"]
        )
        b = B.profile(
            signals(v1_card()),
            {"first_seen": "2026-01-01", "current_since": "2026-01-01", "last_change": {}},
            C.registrable,
            {"url": "https://agent.example.com/.well-known/agent.json"},
            "2026-12-17",
        )
        self.assertEqual(
            (b["continuity"]["current_since"], b["continuity"]["last_change"]["url"]), ("2026-12-17", "2026-12-17")
        )

    def test_defaults_removed_only_from_a2a_fields(self):
        c = v1_card(
            capabilities={"streaming": False, "extensions": [{"uri": "u", "params": {"x": [], "y": ""}}]},
            myExt={"a": []},
        )
        s = A._strip_defaults(c)
        self.assertEqual(s["capabilities"]["extensions"][0]["params"], {"x": [], "y": ""})
        self.assertEqual(s["myExt"], {"a": []})
        self.assertNotIn(
            "extensions",
            A._strip_defaults(v1_card(capabilities={"streaming": False, "extensions": []}))["capabilities"],
        )

    def test_percent_encoded_reserved_characters_keep_cards_apart(self):
        self.assertNotEqual(A.agent_id("https://x.com/a+b.json"), A.agent_id("https://x.com/a%2Bb.json"))
        self.assertTrue(A.same_card("https://x.com/a%7Eb.json", "https://x.com/a~b.json"))
        self.assertIsNone(A.agent_id("https://%78.com/a.json"))


class Review5(unittest.TestCase):
    def test_claim_file_trouble_is_unknown_not_absent(self):
        import email.message

        class R:
            def __init__(self, body, ctype="application/json"):
                self.body, self.headers = body, email.message.Message()
                self.headers["Content-Type"] = ctype

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return self.body[:n]

        real_open, real_pub = SC._strict.open, SC.M.public_host
        SC.M.public_host = lambda h: True
        try:
            for body, ctype, want in [
                (b'{"agents": [', "application/json", SC.UNKNOWN),
                (b'{"a":1,"a":2}', "application/json", SC.UNKNOWN),
                (b"x" * (SC.SMALL + 5), "application/json", SC.UNKNOWN),
                (b"<!doctype html><p>hi", "text/html", None),
                (b"<?xml version='1.0'?><a/>", "application/xml", SC.UNKNOWN),
                (b'"text"', "application/json", SC.UNKNOWN),
                (b'[{"agents": []}]', "application/json", SC.UNKNOWN),
                (b'{"agents": []}', "application/json", {"agents": []}),
            ]:
                SC._strict.open = lambda req, timeout=0, body=body, ctype=ctype: R(body, ctype)
                self.assertEqual(SC.get_json_here("https://example.com/.well-known/synthfide.json"), want, body[:20])
            for code, want in [(403, SC.UNKNOWN), (404, None), (410, None), (500, SC.UNKNOWN)]:

                def boom(req, timeout=0, code=code):
                    raise urllib.error.HTTPError(req.full_url, code, "x", {}, None)

                SC._strict.open = boom
                self.assertEqual(SC.get_json_here("https://example.com/.well-known/synthfide.json"), want, code)
        finally:
            SC._strict.open, SC.M.public_host = real_open, real_pub

    def test_record_that_fails_to_build_is_kept_not_removed(self):
        d = tempfile.mkdtemp()
        try:
            AH.update(d, {"h": signals(v1_card()), "o": other()}, "2026-12-01")
            real = S.identity_record
            S.identity_record = lambda s, ev: (
                (_ for _ in ()).throw(RuntimeError()) if s["id"] == "agent.example.com" else real(s, ev)
            )
            try:
                AH.update(d, {"h": signals(v1_card()), "o": other()}, "2026-12-02")
            except RuntimeError:
                self.fail("one record that fails to build stopped the day's history")
            finally:
                S.identity_record = real
            types = [json.loads(l)["type"] for l in open(os.path.join(d, "events.jsonl"))]
            self.assertNotIn("card_removed", types)
        finally:
            shutil.rmtree(d)

    def test_wrong_types_get_no_defaults_removed_form(self):
        c = v1_card(capabilities={"streaming": "", "pushNotifications": False})
        with self.assertRaises(ValueError):
            A._strip_defaults(c)
        self.assertEqual(len(A.payloads(c)), 1)  # only the card as served
        self.assertEqual(A._strip_defaults(v1_card(description=""))["name"], "Example Agent")
        self.assertNotIn("description", A._strip_defaults(v1_card(description="")))
        bad = v1_card(description="", defaultInputModes=[123])
        with self.assertRaises(ValueError):
            A._strip_defaults(bad)
        self.assertEqual(len(A.payloads(bad)), 1)

    def test_another_card_under_the_same_id_inherits_nothing(self):
        d = tempfile.mkdtemp()
        try:
            old = "https://agent.example.com/.well-known/agent.json"
            AH.update(
                d, {"h": signals(v1_card(), url=old, attempted_at="2026-12-01T01:00:00Z"), "o": other()}, "2026-12-01"
            )
            AH.update(
                d,
                {"h": signals(v1_card(name="X"), url=old, attempted_at="2026-12-02T01:00:00Z"), "o": other()},
                "2026-12-02",
            )
            AH.update(d, {"h": signals(v1_card(), attempted_at="2026-12-03T01:00:00Z"), "o": other()}, "2026-12-03")
            c = AH.context(d, "2026-12-03")["agent.example.com"]
            self.assertEqual(
                (c["first_seen"], c["current_since"], c["last_change"], c["observed"]),
                ("2026-12-03", "2026-12-03", {"url": "2026-12-03"}, 1),
            )
        finally:
            shutil.rmtree(d)
        old_ctx = {
            "first_seen": "2026-01-01",
            "last_change": {"name": "2026-11-01"},
            "changes_30d": 3,
            "observed": 20,
            "reachable_days": 20,
            "events": [{"date": "2026-11-01", "type": "name_changed"}],
        }
        for last, removed in [
            (None, {"url": "https://agent.example.com/.well-known/agent.json", "name": "Old"}),
            ({"url": "https://agent.example.com/.well-known/agent.json"}, None),
        ]:
            p = B.profile(signals(v1_card()), old_ctx, C.registrable, last, "2026-12-17", removed)
            co, re_ = p["continuity"], p["reliability"]
            self.assertEqual(
                (co["first_seen"], co["changes_30d"], co["events"], re_["observed_days_30d"], re_["availability_30d"]),
                ("2026-12-17", 0, [], 0, None),
            )  # no availability days carried over from the old card
            self.assertEqual(
                co["last_change"],
                {"url": "2026-12-17", "reappeared": "2026-12-17"} if removed else {"url": "2026-12-17"},
            )

    def test_back_under_a_new_url_keeps_the_reappeared_mark(self):
        d = tempfile.mkdtemp()
        try:
            old = "https://agent.example.com/.well-known/agent.json"
            AH.update(
                d, {"h": signals(v1_card(), url=old, attempted_at="2026-12-01T01:00:00Z"), "o": other()}, "2026-12-01"
            )
            AH.update(d, {"o": other(), "h": gone(old, at="2026-12-02T01:00:00Z")}, "2026-12-02")
            AH.update(d, {"h": signals(v1_card(), attempted_at="2026-12-03T01:00:00Z"), "o": other()}, "2026-12-03")
            c = AH.context(d, "2026-12-03")["agent.example.com"]
            self.assertEqual(
                (c["first_seen"], c["current_since"], c["last_change"], len(c["events"])),
                ("2026-12-03", "2026-12-03", {"reappeared": "2026-12-03", "url": "2026-12-03"}, 1),
            )
        finally:
            shutil.rmtree(d)


class Regressions(unittest.TestCase):
    """Bugs found while building, each pinned by a test (see tests/regressions.json)."""

    def test_due_reads_times_as_utc(self):
        old = os.environ.get("TZ")
        if os.name == "nt":
            import ctypes

            tzset = ctypes.CDLL("ucrtbase")._tzset
            os.environ["TZ"] = "CST-8"
        else:
            tzset = time.tzset
            os.environ["TZ"] = "Asia/Shanghai"
        try:
            tzset()
            self.assertEqual(time.localtime(1796083200).tm_hour, 8)  # 2026-12-01 00:00 UTC
            info = {"sources": ["x"]}
            prev = {"inputs": SC.fingerprint(info), "card": {"name": "A"}, "attempted_at": "2026-12-01T00:00:00Z"}
            t0 = __import__("calendar").timegm((2026, 12, 1, 0, 0, 0))
            self.assertIsNone(SC.due(prev, info, t0 + 3600))  # one hour later: still fresh in any time zone
            self.assertIsNone(SC.due(prev, info, t0 + 0.75 * 86400))  # 18 hours: fresh (read as local time it is 26)
            self.assertIsNotNone(SC.due(prev, info, t0 + 86400))
        finally:
            if old is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old
            tzset()

    def test_agent_modules_never_shadow_mcp_modules(self):
        import importlib

        here = {f for f in os.listdir(os.path.join(HERE, "..")) if f.endswith(".py")}
        there = {f for f in os.listdir(os.path.join(HERE, "..", "..", "mcp-score")) if f.endswith(".py")}
        self.assertEqual(here & there, set())
        for mcp_name, agent_mod in [("history", AH), ("score", S), ("scan", SC)]:
            m = importlib.import_module(mcp_name)
            self.assertNotEqual(m.__file__, agent_mod.__file__)
            self.assertIn("mcp-score", m.__file__)

    def test_profile_values_are_shown_in_both_languages(self):
        p = B.profile(signals(v1_card()), {}, C.registrable, None, "2026-12-17")
        html = B.agent_page(p, "../../../")
        for en, zh in [B.WORD["unverified"], B.WORD["unsigned"]]:
            self.assertIn(f'<span lang="zh-CN">{zh}</span>', html)
        self.assertIn('lang="zh-CN">卡片与域名关联', html)

    def test_tips_with_braces_do_not_break(self):
        ev = S.evaluate(signals(v1_card()), C.registrable)
        self.assertTrue(any("{" in x["en"] or "synthfide.json" in x["en"] for x in ev["tips"]))

    def test_build_never_writes_outside_its_folders(self):
        bad = signals(v1_card())
        self.assertIsNone(B.ID_RE.match("../etc"))
        self.assertIsNone(B.ID_RE.match("x.com/../../a"))
        self.assertIsNone(B.ID_RE.match("x.com/./a"))
        self.assertIsNone(B.ID_RE.match(".."))
        self.assertIsNotNone(B.ID_RE.match("x.com/a-b~0123456789"))
        for u, i in json.load(open(os.path.join(HERE, "id_vectors.json"), encoding="utf-8")):
            if i:
                self.assertIsNotNone(B.ID_RE.match(i), i)  # every id the rule can make passes the guard
        d = tempfile.mkdtemp()
        try:
            json.dump({"h": bad}, open(os.path.join(d, "s.json"), "w"))
            B.main(os.path.join(d, "s.json"), os.path.join(d, "out"))
            files = [
                os.path.relpath(os.path.join(r, f), os.path.join(d, "out"))
                for r, _, fs in os.walk(os.path.join(d, "out"))
                for f in fs
            ]
            self.assertTrue(all(f.startswith("agents" + os.sep) for f in files), files)
        finally:
            shutil.rmtree(d)

    def test_endpoints_and_payees_are_never_truncated(self):
        ifs = [
            {"url": f"https://agent.example.com/a{i}", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}
            for i in range(25)
        ]
        pays = [{"network": "eip155:1", "address": "0x%040x" % i} for i in range(20)]
        s = signals(
            v1_card(supportedInterfaces=ifs),
            claims={"https://example.com/.well-known/synthfide.json": {"agents": [CARD], "payees": pays}},
        )
        rec = S.identity_record(s, S.evaluate(s, C.registrable))
        self.assertEqual((len(rec["endpoints"]), len(rec["payees"])), (25, 20))
        s["claims"]["https://example.com/.well-known/synthfide.json"]["payees"].append(
            {"network": "eip155:1", "address": "0x" + "f" * 40}
        )
        self.assertIsNone(
            S.identity_record(s, S.evaluate(s, C.registrable))["payees"]
        )  # too many: unknown, never a partial list

    def test_public_text_makes_no_overclaims(self):
        """Wording fixed in review: say what was checked, not who controls what."""
        d = tempfile.mkdtemp()
        try:
            json.dump({"h": signals(v1_card())}, open(os.path.join(d, "s.json"), "w"))
            B.main(os.path.join(d, "s.json"), os.path.join(d, "out"))
            texts = [
                open(os.path.join(r, f), encoding="utf-8").read()
                for r, _, fs in os.walk(os.path.join(d, "out"))
                for f in fs
                if f.endswith(".html")
            ]
        finally:
            shutil.rmtree(d)
        texts += [open(os.path.join(HERE, "..", f), encoding="utf-8").read() for f in ("README.md", "README.zh.md")]
        for bad in (
            "any rewrite of a past day",
            "改写过去任何一天",
            "谁控制它",
            "域名控制权",
            "已核实收款",
            "查清对方",
            "Domain control",
            "verified payout",
            "Prove you control",
            "every change is recorded",
        ):
            for x in texts:
                self.assertNotIn(bad, x)

    def test_without_the_suffix_list_nothing_is_trusted_across_hosts(self):
        reg = lambda h: h  # noqa: E731  what the scripts use when the Public Suffix List is missing
        self.assertFalse(A.same_site("keys.example.com", "agent.example.com", reg))
        self.assertTrue(A.same_site("agent.example.com", "agent.example.com", reg))
        d = tempfile.mkdtemp()  # the build without --psl: a provider site on the parent domain is not the same site
        try:
            json.dump({"h": signals(v1_card())}, open(os.path.join(d, "s.json"), "w"))
            B.main(os.path.join(d, "s.json"), os.path.join(d, "out"))
            p = json.load(open(os.path.join(d, "out", "agents", "api", "agent.example.com.json")))
            self.assertEqual(p["identity"]["provider_site"], "fail")
        finally:
            shutil.rmtree(d)
        src = open(os.path.join(HERE, "..", "agent_scan.py"), encoding="utf-8").read()
        self.assertIn("if _psl else (lambda h: h)", src)  # the scanner command line falls back the same way

    def test_daily_job_keeps_the_mcp_score_independent(self):
        import yaml

        wf = yaml.safe_load(open(os.path.join(HERE, "..", "..", ".github", "workflows", "mcp-score.yml")))
        jobs = wf["jobs"]
        self.assertTrue(jobs.get("agents", {}).get("continue-on-error"))
        self.assertNotIn("directories", jobs)
        self.assertEqual(sorted(jobs["scan"]["needs"]), ["due", "registry"])
        self.assertIn("!cancelled()", jobs["settle"]["if"])
        steps = {s.get("name"): s for s in jobs["settle"]["steps"]}
        for name in ("Restore the last good agent profiles", "Add agent profiles to the site"):
            self.assertTrue(steps[name].get("continue-on-error"), name)
        text = open(os.path.join(HERE, "..", "..", ".github", "workflows", "mcp-score.yml")).read()
        self.assertEqual(
            text.count("--psl /tmp/psl.dat"), 5
        )  # scan hosts, scan signals, history, agent build, site build (find_tool domains)


class Ledger(unittest.TestCase):
    def test_every_fixed_bug_names_tests_that_exist(self):
        led = json.load(open(os.path.join(HERE, "regressions.json"), encoding="utf-8"))
        import test_invariants, test_gates

        classes = list(globals().values()) + list(vars(test_invariants).values()) + list(vars(test_gates).values())
        py = {
            f"{c.__name__}.{n}"
            for c in classes
            if isinstance(c, type) and issubclass(c, unittest.TestCase)
            for n in dir(c)
            if n.startswith("test_")
        }
        ts = open(os.path.join(HERE, "..", "..", "mcp-server", "test", "agents.test.ts"), encoding="utf-8").read()
        ids = [b["id"] for b in led]
        self.assertEqual(len(ids), len(set(ids)))
        for b in led:
            self.assertTrue(b["tests"], b["id"])
            for name in b["tests"]:
                if name.startswith("ts:"):
                    self.assertIn(f'it("{name[3:]}"', ts, b["id"])
                else:
                    self.assertIn(name, py, b["id"])
            self.assertTrue(b.get("replay"), b["id"])

    def test_every_fixed_bug_was_caught_on_the_code_before_its_fix(self):
        """replay.json is written by tests/replay.py, which CI runs again on every pull request."""
        led = json.load(open(os.path.join(HERE, "regressions.json"), encoding="utf-8"))
        rep = json.load(open(os.path.join(HERE, "replay.json"), encoding="utf-8"))
        self.assertEqual(sorted(rep), sorted(b["id"] for b in led))
        for b in led:
            r = rep[b["id"]]
            self.assertEqual(sorted(r["before"]), sorted(b["tests"]), b["id"])
            self.assertEqual(sorted(r["now"]), sorted(b["tests"]), b["id"])
            ok = {"pass", "fail", "crash", "skipped", "error"}
            self.assertTrue(set(r["before"].values()) <= ok and set(r["now"].values()) <= ok, b["id"])
            # caught is recomputed here, never taken from the stored flag
            self.assertTrue(all(v == "pass" for v in r["now"].values()), b["id"])
            self.assertTrue(any(v in ("fail", "crash") for v in r["before"].values()), b["id"])
            self.assertEqual(r["caught"], True, b["id"])
            self.assertEqual(
                sorted(r["why"]), sorted(t for t, v in r["before"].items() if v in ("fail", "crash")), b["id"]
            )


if __name__ == "__main__":
    unittest.main()


class EvidenceReads(unittest.TestCase):
    """Profile evidence: status words in both languages; a signature that did not verify says so before its reason."""

    def test_words(self):
        self.assertIn('<span lang="zh-CN">已核实</span>', B.evidence_text("verified", "signature"))
        self.assertIn("签名未通过核验", B.evidence_text("kid not found in JWKS", "signature"))
        self.assertNotIn("签名未通过核验", B.evidence_text("A2A 1.0", "fields"))
