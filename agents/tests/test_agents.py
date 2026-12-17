import base64, gzip, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(1, os.path.join(HERE, "..", "..", "mcp-score"))
import agent_card as A  # noqa: E402
import agent_score as S  # noqa: E402
import agent_history as AH  # noqa: E402
import claims as C  # noqa: E402
import agent_scan as SC  # noqa: E402

from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, ed25519  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature  # noqa: E402

REG = C.registrable


def v1_card(**kw):
    c = {
        "name": "Example Agent", "description": "Answers questions about weather.",
        "supportedInterfaces": [{"url": "https://agent.example.com/a2a/v1", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}],
        "provider": {"organization": "Example Inc", "url": "https://example.com"},
        "version": "1.0.0", "documentationUrl": "https://example.com/docs",
        "capabilities": {"streaming": False, "pushNotifications": False, "extensions": []},
        "securitySchemes": {"bearer": {"httpAuthSecurityScheme": {"scheme": "Bearer"}}},
        "defaultInputModes": ["text/plain"], "defaultOutputModes": ["text/plain"],
        "skills": [{"id": "wx", "name": "Weather", "description": "Forecasts", "tags": ["weather"]}],
    }
    c.update(kw)
    return c


def ec_jwk(key, kid="k1"):
    n = key.public_key().public_numbers()
    return {"kty": "EC", "crv": "P-256", "kid": kid, "x": A.b64e(n.x.to_bytes(32, "big")), "y": A.b64e(n.y.to_bytes(32, "big"))}


def sign(card, key, jku="https://example.com/jwks.json", kid="k1", strip=True):
    prot = A.b64e(json.dumps({"alg": "ES256", "typ": "JOSE", "kid": kid, "jku": jku}).encode())
    body = {k: v for k, v in card.items() if k != "signatures"}
    payload = A.jcs(A._strip_defaults(body) if strip else body).encode()
    der = key.sign((prot + "." + A.b64e(payload)).encode(), ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    return dict(card, signatures=[{"protected": prot, "signature": A.b64e(r.to_bytes(32, "big") + s.to_bytes(32, "big"))}])


def signals(card, **kw):
    s = {"host": "agent.example.com", "url": "https://agent.example.com/.well-known/agent-card.json", "id": "agent.example.com",
         "card": card, "docs": True, "security_txt": "https://agent.example.com/.well-known/security.txt", "jwks": {}, "claims": {},
         "reachable": True, "checked_at": "2026-12-17T00:00:00Z"}
    s.update(kw)
    return s


class Canonical(unittest.TestCase):
    def test_rfc8785_examples(self):
        self.assertEqual(A.jcs({"b": 1, "a": [True, None, "x"]}), '{"a":[true,null,"x"],"b":1}')
        self.assertEqual(A.jcs(1.0), "1")
        self.assertEqual(A.jcs(1e21), "1e+21")
        self.assertEqual(A.jcs(0.000001), "0.000001")
        self.assertEqual(A.jcs("\u2028\n\""), '"\u2028\\n\\""')
        # keys sort by UTF-16 code units: U+FFFD sorts after an astral character's surrogate pair
        self.assertEqual(A.jcs({"\ufffd": 1, "\U0001F600": 2}), '{"\U0001F600":2,"\ufffd":1}')

    def test_spec_example(self):
        """The canonical payload printed in A2A v1.0 section 8.4.1."""
        card = {"name": "Example Agent", "description": "An example agent that echoes messages.",
                "supportedInterfaces": [{"url": "https://example.com/a2a/v1", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}],
                "version": "1.0.0", "capabilities": {"streaming": False, "pushNotifications": False, "extensions": []},
                "defaultInputModes": ["text/plain"], "defaultOutputModes": ["text/plain"],
                "skills": [{"id": "echo", "name": "Echo", "description": "Echoes the input.", "tags": ["echo"]}]}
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
        self.assertEqual(A.verify(sign(v1_card(), self.key, strip=False), "agent.example.com", self.jwks, REG)["status"], "verified")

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
        self.assertEqual(A.verify(sign(v1_card(), self.key, kid="nope"), "agent.example.com", self.jwks, REG)["status"], "failed")
        self.assertEqual(A.verify(sign(v1_card(), self.key), "agent.example.com", {"https://example.com/jwks.json": "unknown"}, REG)["status"], "unverifiable")

    def test_unsigned_and_garbage(self):
        self.assertEqual(A.verify(v1_card(), "agent.example.com", {}, REG)["status"], "unsigned")
        self.assertEqual(A.verify(v1_card(signatures=[{"protected": "!!", "signature": "x"}]), "agent.example.com", {}, REG)["status"], "failed")

    def test_ed25519(self):
        k = ed25519.Ed25519PrivateKey.generate()
        pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        jwk = {"kty": "OKP", "crv": "Ed25519", "kid": "e", "x": A.b64e(pub)}
        prot = A.b64e(json.dumps({"alg": "EdDSA", "kid": "e", "jku": "https://example.com/k.json"}).encode())
        c = v1_card()
        sig = k.sign((prot + "." + A.b64e(A.payloads(c)[0])).encode())
        c["signatures"] = [{"protected": prot, "signature": A.b64e(sig)}]
        self.assertEqual(A.verify(c, "agent.example.com", {"https://example.com/k.json": {"keys": [jwk]}}, REG)["status"], "verified")


class Ids(unittest.TestCase):
    def test_agent_id(self):
        self.assertEqual(A.agent_id("https://Agent.Example.com/.well-known/agent-card.json"), "agent.example.com")
        self.assertEqual(A.agent_id("https://x.com/.well-known/agent.json"), "x.com")
        self.assertEqual(A.agent_id("https://x.com/agents/../a%20b/card.json"), "x.com/a-b/card")
        self.assertEqual(A.agent_id("https://x.com/agents/a b/card.json"), "x.com/agents/a-b/card")
        self.assertEqual(A.agent_id("https://x.com:8443/c.json"), "x.com:8443/c")

    def test_legacy_card(self):
        c = {"name": "Old", "description": "d", "url": "https://x.com/a2a", "version": "1", "protocolVersion": "0.3.0",
             "capabilities": {}, "defaultInputModes": ["text"], "defaultOutputModes": ["text"],
             "skills": [{"id": "a", "name": "A", "description": "d", "tags": []}]}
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
        return signals(c, jwks={"https://example.com/jwks.json": {"keys": [ec_jwk(self.key)]}},
                       claims={"https://agent.example.com/.well-known/synthfide.json": None,
                               "https://example.com/.well-known/synthfide.json": {"agents": ["agent.example.com"], "payees": [{"network": "eip155:8453", "address": "0xAbCdEf0000000000000000000000000000000001"}]}}, **kw)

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
        s["claims"]["https://example.com/.well-known/synthfide.json"]["agents"] = ["other.example.com"]
        r = S.evaluate(s, REG)
        self.assertEqual(r["status"]["domain_claim"], S.FAIL)
        self.assertEqual(r["payees"], [])

    def test_provider_elsewhere(self):
        r = S.evaluate(signals(v1_card(provider={"organization": "X", "url": "https://other.org"})), REG)
        self.assertEqual(r["status"]["provider_site"], S.FAIL)


class History(unittest.TestCase):
    def test_chain_and_events(self):
        d = tempfile.mkdtemp()
        try:
            key = ec.generate_private_key(ec.SECP256R1())
            s = signals(v1_card())
            AH.update(d, {"h": s}, "2026-12-01")
            s2 = signals(v1_card(name="Renamed"), reachable=False)
            AH.update(d, {"h": s2}, "2026-12-02")
            self.assertEqual(AH.update(d, {"h": s2}, "2026-12-02"), {"date": "2026-12-02", "skipped": True})
            AH.update(d, {}, "2026-12-03")
            self.assertEqual(AH.H.verify(d), [])
            ev = [json.loads(l)["type"] for l in open(os.path.join(d, "events.jsonl"))]
            self.assertEqual(ev, ["first_seen", "name_changed", "unreachable", "card_removed"])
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
        reg = [{"server": {"name": "com.example/mcp", "remotes": [{"url": "https://mcp.example.com/sse"}], "websiteUrl": "https://docs.example.com"}},
               {"server": {"name": "io.github.someone/x", "remotes": [{"url": "https://raw.githubusercontent.com/a"}]}}]
        h = SC.hosts_from(reg, "# comment\nagents.example.org\nhttps://x.example.net/card.json  # mine\n")
        self.assertEqual(sorted(h), ["agents.example.org", "docs.example.com", "example.com", "mcp.example.com", "x.example.net"])
        self.assertEqual(h["example.com"]["mcp"], ["com.example/mcp"])
        self.assertEqual(h["x.example.net"]["urls"], ["https://x.example.net/card.json"])

    def test_fetch_card_tries_new_then_old_well_known_path(self):
        seen = []

        def fake(url, **kw):
            seen.append(url)
            if url.endswith("/agent.json"):
                return 200, json.dumps({"name": "Old", "url": "https://a.example.com/a2a"}).encode()
            return 404, b""
        real, SC.M.http = SC.M.http, fake
        try:
            url, st, card = SC.fetch_card("a.example.com")
            self.assertEqual((url, st, card["name"]), ("https://a.example.com/.well-known/agent.json", 200, "Old"))
            self.assertEqual(seen, ["https://a.example.com/.well-known/agent-card.json", "https://a.example.com/.well-known/agent.json"])
            SC.M.http = lambda url, **kw: (200, b"<html>not json</html>")
            self.assertEqual(SC.fetch_card("a.example.com"), (None, 404, None))
            SC.M.http = lambda url, **kw: (0, b"")
            self.assertEqual(SC.fetch_card("a.example.com"), (None, 0, None))  # unreachable is unknown, not "no card"
        finally:
            SC.M.http = real

    def test_private_addresses_refused(self):
        self.assertEqual(SC.M.http("https://127.0.0.1/.well-known/agent-card.json"), (403, b""))
        self.assertEqual(SC.M.http("http://example.com/x"), (403, b""))


if __name__ == "__main__":
    unittest.main()
