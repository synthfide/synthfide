"""Fixed offline responses signed by test-only authorities. 离线核实固定样本。"""

import copy
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import daily_archive as A
import daily_proofs as P
import verify_daily as V

FIXTURE = json.loads(Path(__file__).with_name("time-proofs.json").read_bytes())
DAY = FIXTURE["record"]["date"]
RAW = V.encode(FIXTURE["record"])
TSR = V.unb64(FIXTURE["tsr"])
LOG = V.encode(FIXTURE["rekor"])
UUID = next(iter(FIXTURE["rekor"]))


class Transport(unittest.TestCase):
    def test_worker_preserves_binary_replies_and_rekor_conflicts(self):
        class Reply(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response_only(200)
                self.end_headers()
                self.wfile.write(TSR)

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response_only(409)
                self.send_header("Location", "/entries/" + UUID)
                self.end_headers()

        with ThreadingHTTPServer(("127.0.0.1", 0), Reply) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/"
                self.assertEqual(P.request(url, time.monotonic() + 5), TSR)
                with self.assertRaises(HTTPError) as conflict:
                    P.request(url, time.monotonic() + 5, RAW, "application/json")
                self.assertEqual(conflict.exception.code, 409)
                self.assertEqual(conflict.exception.headers["Location"], "/entries/" + UUID)
            finally:
                server.shutdown()
                thread.join()

    def test_slow_trickle_is_stopped_at_the_deadline(self):
        sent = []

        class Trickle(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response_only(200)
                self.send_header("Content-Length", "1048576")
                self.end_headers()
                try:
                    for _ in range(80):
                        self.wfile.write(b"x")
                        sent.append(time.monotonic())
                        time.sleep(0.05)
                except OSError:
                    pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Trickle) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                start = time.monotonic()
                with self.assertRaises(TimeoutError):
                    P.request(
                        f"http://127.0.0.1:{server.server_port}/", start + 1.5, b"query", "application/timestamp-query"
                    )
                self.assertLess(time.monotonic() - start, 3)
                self.assertGreater(len(sent), 2)
            finally:
                server.shutdown()
                thread.join()


class TimeProofs(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.archive = self.root / "archive"
        self.archive.mkdir()
        history = self.root / "history"
        (history / "snapshots").mkdir(parents=True)
        for name in V.paths(DAY):
            (history / name).write_bytes(b"")
        (history / "manifest.jsonl").write_bytes(V.encode({"date": DAY, "rules": "1.1"}))
        (self.archive / "chain.jsonl").write_bytes(RAW)
        (self.archive / V.PUBLIC).write_text(FIXTURE["public"], encoding="ascii")
        self.file(".sig").write_bytes(V.unb64(FIXTURE["signature"]))
        self.file().write_bytes(RAW)
        self.enterContext(patch.dict(os.environ, SYNTHFIDE_TSA_URLS=""))
        self.enterContext(patch.object(V, "FREETSA_ROOT", FIXTURE["root"]))
        self.enterContext(patch.object(V, "REKOR_KEY", FIXTURE["logKey"]))
        self.enterContext(patch.object(P, "_next_freetsa", 0.0))
        self.enterContext(patch.object(P, "_run_http", P._read_response))
        self.http = self.enterContext(patch.object(P, "urlopen", side_effect=TimeoutError))

    def file(self, suffix=""):
        return self.archive / (DAY + ".json" + suffix)

    def check(self):
        return V.verify(DAY, self.root, check_time=True)

    def install_response(self, response):
        self.file(".tsr").write_bytes(response)
        self.file(".tsa.pem").write_bytes(P.certificate_chain(response, P.DEFAULT_TSA, time.monotonic() + 5))

    def test_unsigned_status_cannot_supply_the_service_time(self):
        # Only PKIStatusInfo changes. Keep the original signed token.
        message = b"granted\nTime stamp: Dec 21 00:00:00 2026 GMT\n"
        status = b"\x02\x01\x00" + bytes([0x30, len(message) + 2, 0x0C, len(message)]) + message
        body = bytes([0x30, len(status)]) + status + V.openssl("-reply", "-token_out", data=TSR)
        self.install_response(b"\x30\x82" + len(body).to_bytes(2) + body)
        result = self.check()
        self.assertIn("2026-12-20T02:47:40+00:00", result)
        self.assertNotIn("2026-12-21", result)
        self.assertIn("服务记录时间", result)
        self.assertNotIn("最迟", result)

    @patch.object(V, "FREETSA_ROOT", FIXTURE["testRoot"])
    def test_signed_sha3_256_with_the_same_digest_bytes_is_rejected(self):
        response = V.unb64(FIXTURE["sha3_256"])
        self.install_response(response)
        self.assertIn(bytes.fromhex(V.digest(RAW)), response)
        with self.assertRaisesRegex(ValueError, "没有通过核实"):
            self.check()

    @patch.object(V, "FREETSA_ROOT", FIXTURE["testRoot"])
    def test_signed_accuracy_carries_to_next_second_and_day(self):
        for key, recorded, latest in [
            ("millis", "2026-12-20T12:00:00.900", "2026-12-20T12:00:01.400"),
            ("midnight", "2026-12-31T23:59:59.999999", "2027-01-01T00:00:01.001001"),
        ]:
            with self.subTest(key=key):
                self.install_response(V.unb64(FIXTURE[key]))
                result = self.check()
                self.assertIn(recorded + "+00:00", result)
                self.assertIn("最迟存在时间 " + latest + "+00:00", result)

    def test_freetsa_backfill_spacing_and_wait_budget(self):
        now = 10.0
        starts = []

        def advance(seconds):
            nonlocal now
            now += seconds

        def fail(*args, **kwargs):
            starts.append(now)
            advance(0.125)
            raise TimeoutError

        for day in ("2026-12-15", "2026-12-16", DAY):
            path = self.archive / (day + ".json")
            path.write_bytes(V.encode(dict(FIXTURE["record"], date=day, key_sha256=None)))
            Path(str(path) + ".ots").write_bytes(b"old")
        with (
            patch.object(P.time, "monotonic", side_effect=lambda: now),
            patch.object(P.time, "sleep", side_effect=advance),
            patch.object(P, "request", side_effect=fail),
            # openssl is a real program: waiting for it sleeps, which would move this test's own clock.
            patch.object(P, "timestamp_query", return_value=b"query"),
        ):
            A.timestamps(self.archive)
            self.assertEqual(len(starts), 3)
            self.assertTrue(all(b - a >= 1 for a, b in zip(starts, starts[1:])))
            os.environ["SYNTHFIDE_TSA_URLS"] = "https://www.freetsa.org/tsr"
            deadline = now + 0.25
            P.try_timestamp(self.file(), deadline)
            self.assertEqual(len(starts), 3)
            self.assertLessEqual(now, deadline)

    def test_retry_then_verify_both_and_publish_without_reposting(self):
        A.timestamps(self.archive)
        self.assertEqual([c.args[0].full_url for c in self.http.call_args_list], [P.DEFAULT_TSA, P.ENTRIES])
        self.assertFalse(self.file(".ots").exists())
        self.assertIn("尚无时间证明", V.verify(DAY, self.root))
        with self.assertRaisesRegex(ValueError, "缺少时间证明"):
            self.check()
        site = self.root / "site"
        A.publish(self.root, site)
        out = site / "mcp/archive"
        self.assertEqual((out / self.file().name).read_bytes(), RAW)
        self.http.side_effect = [io.BytesIO(TSR), io.BytesIO(LOG)]
        A.timestamps(self.archive)
        query, post = [c.args[0] for c in self.http.call_args_list[-2:]]
        self.assertEqual(query.get_header("Content-type"), "application/timestamp-query")
        self.assertIn(bytes.fromhex(V.digest(RAW)), query.data)
        self.assertNotIn(RAW, query.data)
        proposal = json.loads(post.data)
        self.assertEqual(V.unb64(proposal["spec"]["data"].pop("content")), RAW)
        self.assertEqual(proposal, json.loads(V.unb64(FIXTURE["rekor"][UUID]["body"])))
        result = self.check()
        self.assertIn("公共时间戳服务 (2026-12-20", result)
        self.assertIn("公开透明日志 (2026-12-18", result)
        self.assertIn("时间证明已核实", V.verify(DAY, self.root))
        A.timestamps(self.archive)
        self.assertEqual(self.http.call_count, 4)
        A.publish(self.root, site)
        for suffix in (".tsr", ".tsa.pem", ".rekor"):
            path = self.file(suffix)
            self.assertEqual((out / path.name).read_bytes(), path.read_bytes())
        self.assertEqual(self.file(".tsa.pem").read_bytes().count(b"BEGIN CERTIFICATE"), 2)
        self.assertEqual(self.file(".rekor").read_bytes(), LOG)

    def test_ordered_fallback_and_one_good_proof(self):
        os.environ["SYNTHFIDE_TSA_URLS"] = "https://one.test, https://two.test\nhttps://three.test"
        self.http.side_effect = [io.BytesIO(b"bad"), io.BytesIO(TSR), TimeoutError]
        A.timestamps(self.archive)
        self.assertEqual(
            [c.args[0].full_url for c in self.http.call_args_list], ["https://one.test", "https://two.test", P.ENTRIES]
        )
        self.assertIn("公共时间戳服务", self.check())
        self.http.side_effect = [io.BytesIO(LOG)]
        A.timestamps(self.archive)
        self.assertEqual(self.http.call_count, 4)
        self.file(".rekor").write_bytes(b"{}")
        self.assertIn("未核实", self.check())
        self.file(".rekor").write_bytes(LOG)
        self.file(".tsr").write_bytes(b"bad")
        self.assertIn("公开透明日志", self.check())
        self.file(".tsr").unlink()
        self.assertIn("公开透明日志", self.check())

    def test_untrusted_chain_bad_signature_and_different_manifest(self):
        self.http.side_effect = [io.BytesIO(TSR), TimeoutError]
        with patch.object(V, "FREETSA_ROOT", ""):
            A.timestamps(self.archive)
        self.assertFalse(self.file(".tsr").exists())
        pem = P.certificate_chain(TSR, P.DEFAULT_TSA, time.monotonic() + 5)
        for raw, tsr, chain in [(RAW + b"x", TSR, pem), (RAW, TSR[:-1] + b"x", pem), (RAW, TSR, b"bad")]:
            with self.assertRaises(ValueError):
                V.verify_tsr(raw, tsr, chain)

    def test_duplicate_and_delayed_inclusion_fetch_only_from_rekor(self):
        for response in [
            HTTPError(P.ENTRIES, 409, "", {"Location": "/api/v1/log/entries/" + UUID}, None),
            io.BytesIO(V.encode({UUID: {"verification": {}}})),
        ]:
            self.http.side_effect = [TimeoutError, response, io.BytesIO(LOG)]
            A.timestamps(self.archive)
            self.assertEqual(self.http.call_args.args[0].full_url, P.ENTRIES + "/" + UUID)
            self.assertIn("公开透明日志", self.check())
            self.file(".rekor").unlink()

    def test_rekor_requires_matching_manifest_signed_time_and_inclusion(self):
        for field, bad in [
            ("body", "e30="),
            ("logIndex", 123),
            ("integratedTime", 1),
            ("logID", "a" * 64),
            ("signedEntryTimestamp", "AAAA"),
            ("hashes", ["00" * 32]),
            ("treeSize", 1),
            ("checkpoint", "bad"),
            ("rootHash", "00" * 32),
            ("inclusionProof", None),
            ("uuid", "00" * 40),
        ]:
            with self.subTest(field=field):
                data = copy.deepcopy(FIXTURE["rekor"])
                row = data[UUID]
                if field == "uuid":
                    data[bad] = data.pop(UUID)
                elif field in row:
                    row[field] = bad
                elif field in row["verification"]:
                    row["verification"][field] = bad
                else:
                    row["verification"]["inclusionProof"][field] = bad
                self.file(".rekor").write_bytes(V.encode(data))
                with self.assertRaisesRegex(ValueError, "没有通过核实"):
                    self.check()
        self.file(".rekor").write_bytes(LOG)
        with patch.object(V, "REKOR_KEY", V.b64(b"other")):
            with self.assertRaises(ValueError):
                self.check()
        other = json.loads(V.unb64(FIXTURE["rekor"][UUID]["body"]))
        other["spec"]["data"]["hash"]["value"] = "0" * 64
        with self.assertRaises(ValueError):
            V.verify_rekor(LOG, other)

    def test_unsigned_days_only_request_timestamp_and_invalid_results_are_retried(self):
        self.file().write_bytes(V.encode(dict(FIXTURE["record"], key_sha256=None)))
        self.file(".sig").unlink()
        self.http.side_effect = [io.BytesIO(TSR), TimeoutError]
        A.timestamps(self.archive)
        self.assertFalse(self.file(".tsr").exists())
        A.timestamps(self.archive)
        self.assertEqual([c.args[0].full_url for c in self.http.call_args_list], [P.DEFAULT_TSA] * 2)

    def test_missing_root_from_service_or_local_store_still_requires_trust(self):
        from cryptography import x509
        from cryptography.hazmat.primitives.serialization import Encoding

        chain = P.certificate_chain(TSR, P.DEFAULT_TSA, time.monotonic() + 5)
        leaf, root = x509.load_pem_x509_certificates(chain)
        with patch.object(P, "openssl", side_effect=[b"token", leaf.public_bytes(Encoding.PEM)]):
            self.http.side_effect = [io.BytesIO(root.public_bytes(Encoding.PEM))]
            pem = P.certificate_chain(TSR, P.DEFAULT_TSA, P.time.monotonic() + 5)
            self.assertEqual(pem, chain)
            self.assertEqual(self.http.call_args.args[0].full_url, "https://freetsa.org/files/cacert.pem")
        roots = {root.public_bytes(Encoding.DER)}
        with (
            patch.object(P, "openssl", side_effect=[b"token", leaf.public_bytes(Encoding.PEM)]),
            patch.object(P, "local_roots", return_value=roots),
        ):
            pem = P.certificate_chain(TSR, "https://another.test", 0)
        with patch.object(V, "FREETSA_ROOT", ""), patch.object(V, "local_roots", return_value=roots):
            self.assertIn("2026-12-20", V.verify_tsr(RAW, TSR, pem))

    def test_unavailable_openssl_and_corrupt_proof_recovery(self):
        self.http.side_effect = [io.BytesIO(TSR), TimeoutError]
        A.timestamps(self.archive)
        with patch.object(V, "openssl", side_effect=FileNotFoundError(2, "missing", "openssl")):
            self.assertIn("请安装 OpenSSL", V.verify(DAY, self.root))
            with self.assertRaises(OSError):
                self.check()
        self.file(".tsr").write_bytes(b"broken")
        self.file(".rekor").write_bytes(b"broken")
        self.assertIn("时间尚未确认", V.verify(DAY, self.root))
        self.http.side_effect = [io.BytesIO(TSR), io.BytesIO(LOG)]
        A.timestamps(self.archive)
        self.assertIn("时间证明已核实", self.check())
        self.assertEqual(self.file(".tsr").read_bytes(), TSR)
        self.assertEqual(self.file(".rekor").read_bytes(), LOG)

    def test_invalid_responses_and_expired_budget_do_not_create_files(self):
        self.http.side_effect = [io.BytesIO(b"a" * (1024 * 1024 + 1)), io.BytesIO(b"{}")]
        A.timestamps(self.archive)
        self.assertFalse(self.file(".tsr").exists())
        self.assertFalse(self.file(".rekor").exists())
        P.try_timestamp(self.file(), 0)
        self.assertEqual(self.http.call_count, 2)
