import pathlib

"""The daily feedback run: settles what a program can settle, reads usage counts from D1, keeps report text out of the public summary."""
import io, json, os, sqlite3, sys, unittest
from contextlib import redirect_stderr
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import feedback_daily as F


class FakeKV:
    def __init__(self, items=None):
        self.d = dict(items or {})
        self.exp = {}
        self.operations = []

    def keys(self, prefix):
        self.operations.append(("list", prefix))
        return [
            {"name": k, **({"expiration": self.exp[k]} if k in self.exp else {})}
            for k in sorted(self.d)
            if k.startswith(prefix)
        ]

    def get(self, k):
        self.operations.append(("read", k))
        return self.d.get(k)

    def put(self, k, v, expiration=None, ttl=None):
        self.operations.append(("write", k))
        self.d[k] = v
        if expiration:
            self.exp[k] = expiration

    def usage(self, day, week):
        self.operations.append(("usage", day, week))
        return (
            {"counts": {"check_mcp|verify|ok|<50ms": 5, "check_mcp|-|not_found|<50ms": 1}},
            {"counts": {"check_mcp|verify|ok|<50ms": 3}},
        )


NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)


def rep(**kw):
    r = {
        "ref": "fb_aaaaaaaaaaaa",
        "created": "2026-12-17T10:00:00.000Z",
        "updated": "2026-12-17T10:00:00.000Z",
        "day": "2026-12-17",
        "source": "web",
        "kind": "wrong_data",
        "count": 1,
        "lang": "en",
        "status": "received",
        "server": "io.github.a/b",
        "check": "license",
        "check_status": "miss",
    }
    r.update(kw)
    return r


class Settle(unittest.TestCase):
    def test_changed_check_is_answered_with_both_states(self):
        st, note = F.settle(
            rep(),
            "2026-12-18",
            lambda n: {"checked_at": "2026-12-18T08:00:00Z", "status": {"license": "pass"}},
            lambda t: None,
        )
        self.assertEqual(st, "rechecked")
        self.assertIn("is now met", note["en"])
        self.assertIn("已满足", note["zh"])

    def test_unchanged_check_says_so_with_evidence(self):
        st, note = F.settle(
            rep(),
            "",
            lambda n: {
                "checked_at": "2026-12-18T08:00:00Z",
                "status": {"license": "miss"},
                "evidence": {"license": {"en": "no LICENSE file", "zh": "没有 LICENSE 文件"}},
            },
            lambda t: None,
        )
        self.assertEqual(st, "unchanged")
        self.assertIn("no LICENSE file", note["en"])

    def test_agent_report_without_the_old_state_gets_a_neutral_answer(self):
        st, note = F.settle(
            rep(check_status=None),
            "",
            lambda n: {"checked_at": "2026-12-18T08:00:00Z", "status": {"license": "pass"}},
            lambda t: None,
        )
        self.assertEqual(st, "rechecked")
        self.assertNotIn("when you reported", note["en"])

    def test_waits_until_the_evidence_is_read_again(self):
        self.assertIsNone(
            F.settle(
                rep(),
                "",
                lambda n: {"checked_at": "2026-12-17T09:00:00Z", "status": {"license": "pass"}},
                lambda t: None,
            )
        )
        self.assertIsNone(F.settle(rep(), "", lambda n: None, lambda t: None))

    def test_only_received_reports_and_known_checks(self):
        self.assertIsNone(
            F.settle(rep(status="fixed"), "", lambda n: {"checked_at": "2027", "status": {}}, lambda t: None)
        )
        self.assertIsNone(
            F.settle(rep(check="nope"), "", lambda n: {"checked_at": "2027", "status": {}}, lambda t: None)
        )
        self.assertIsNone(
            F.settle(rep(kind="idea", message="x"), "", lambda n: {"checked_at": "2027", "status": {}}, lambda t: None)
        )

    def test_add_request_answered_once_it_can_be_looked_up(self):
        r = rep(kind="add_request", target="@x/y", server=None, check=None)
        self.assertIsNone(F.settle(r, "", lambda n: None, lambda t: {"status": "unscored", "name": "io.github.x/y"}))
        st, note = F.settle(
            r,
            "",
            lambda n: None,
            lambda t: {
                "status": "scored",
                "name": "io.github.x/y",
                "page": "https://synthfide.com/mcp/s/io.github.x/y/",
            },
        )
        self.assertEqual(st, "now_listed")
        self.assertIn("https://synthfide.com/mcp/s/io.github.x/y/", note["zh"])


class Run(unittest.TestCase):
    def test_steps_appear_only_with_the_private_note_and_expire_with_it(self):
        kv = FakeKV({"fb:a": json.dumps(rep(kind="other", message="boat stopped", steps=[[4, "board", 2]]))})
        out = io.StringIO()
        F.run(kv, NOW, out=out)
        self.assertNotIn("board", out.getvalue())
        F.run(kv, NOW, out=out, show=True)
        self.assertIn("boat stopped", out.getvalue())
        self.assertIn("4s board ×2", out.getvalue())
        self.assertNotIn("board", kv.d["digest:2026-12-17"])

    def test_full_run(self):
        kv = FakeKV(
            {
                "fb:fb_aaaaaaaaaaaa": json.dumps(rep()),
                "fb:fb_bbbbbbbbbbbb": json.dumps(
                    rep(
                        ref="fb_bbbbbbbbbbbb",
                        kind="broken",
                        message="SECRET-LOOKING user text",
                        check=None,
                        day="2026-12-17",
                        source="agent",
                        impact="workaround",
                    )
                ),
                "sig:2026-12-17:a": json.dumps(
                    {
                        "counts": {"check_mcp|verify|ok|<50ms": 3, "check_mcp|-|not_found|<50ms": 1},
                        "missing": {"@x/y": 1},
                    }
                ),
                "sig:2026-12-17:b": json.dumps({"counts": {"check_mcp|verify|ok|<50ms": 2}, "missing": {}}),
                "sig:2026-12-18:c": json.dumps({"counts": {"check_mcp|verify|ok|<50ms": 9}}),
            }
        )
        kv.exp["fb:fb_aaaaaaaaaaaa"] = 1799999999
        out = io.StringIO()
        settled, text = F.run(
            kv,
            NOW,
            server_data=lambda n: {"checked_at": "2026-12-18T08:00:00Z", "status": {"license": "pass"}},
            lookup=lambda t: None,
            out=out,
        )
        self.assertEqual(settled, 1)
        self.assertEqual(json.loads(kv.d["fb:fb_aaaaaaaaaaaa"])["status"], "rechecked")
        self.assertEqual(kv.exp["fb:fb_aaaaaaaaaaaa"], 1799999999)  # keeps its original expiry
        self.assertIn(("usage", "2026-12-17", "2026-12-10"), kv.operations)
        self.assertIn("7 days earlier: 3 calls", text)
        self.assertIn("6 calls, error rate 0.0%, not-found rate 16.7%", text)
        self.assertIn("verify: 5", text)
        self.assertIn("SECRET-LOOKING user text", text)
        self.assertNotIn("@x/y", text)  # names that were looked up are never kept, even from old batches
        self.assertNotIn("SECRET-LOOKING", out.getvalue())  # report text never reaches the public summary
        self.assertIn("Feedback / 反馈", out.getvalue())
        self.assertIn("本次自动回复：1", out.getvalue())
        self.assertIn("未找到结果占比：16.7%", out.getvalue())
        self.assertIn("digest:2026-12-17", kv.d)

    def test_thousands_of_legacy_keys_cost_no_operations_even_on_rerun(self):
        kv = FakeKV({f"sig:2026-12-17:{i}": "{}" for i in range(5000)})
        for _ in range(2):
            F.run(kv, NOW, out=io.StringIO())
        self.assertEqual(
            kv.operations, [("list", "fb:"), ("usage", "2026-12-17", "2026-12-10"), ("write", "digest:2026-12-17")] * 2
        )
        self.assertEqual(len(kv.d), 5001)

    def test_failed_usage_rerun_preserves_complete_digest_with_writes_available(self):
        kv = FakeKV()
        key = "digest:2026-12-17"
        F.run(kv, NOW, out=io.StringIO())
        saved = kv.d[key]
        self.assertIn("6 calls", saved)
        self.assertIn("7 days earlier: 3 calls", saved)

        def fail(*args):
            raise RuntimeError("private")

        kv.usage = fail
        out, warnings = io.StringIO(), io.StringIO()
        with redirect_stderr(warnings):
            _, text = F.run(kv, NOW, out=out)
        self.assertEqual(kv.d[key], saved)
        self.assertEqual(kv.operations.count(("write", key)), 1)
        self.assertIn("usage counts unavailable / 暂时无法读取使用统计", out.getvalue())
        self.assertIn("未更新日报", warnings.getvalue())
        self.assertIn("暂时无法读取使用统计", text)
        self.assertNotIn("private", out.getvalue() + warnings.getvalue())
        self.assertNotIn("0.0%", text)

    def test_empty_usage_is_a_successful_run(self):
        kv = FakeKV()
        kv.usage = lambda *args: (None, None)
        out = io.StringIO()
        _, text = F.run(kv, NOW, out=out)
        self.assertEqual(kv.d["digest:2026-12-17"], text)
        self.assertIn("当天没有使用记录", text)
        self.assertIn("No usage recorded for this day / 当天没有使用记录", out.getvalue())

    def test_write_block_keeps_summary_honest(self):
        class Down(FakeKV):
            def put(self, *args, **kwargs):
                raise RuntimeError("private")

        kv = Down({"fb:fb_aaaaaaaaaaaa": json.dumps(rep(message="private"))})
        out, warnings = io.StringIO(), io.StringIO()
        with redirect_stderr(warnings):
            settled, text = F.run(kv, NOW, server_data=lambda n: {"checked_at": "2027"}, out=out)
        self.assertEqual(settled, 0)
        self.assertIn("本次自动回复：0", out.getvalue())
        self.assertIn("Daily report could not be saved. / 日报保存失败。", warnings.getvalue())
        self.assertNotIn("private", out.getvalue() + warnings.getvalue())
        self.assertIn("6 calls", text)
        self.assertEqual(json.loads(kv.d["fb:fb_aaaaaaaaaaaa"])["status"], "received")

    def test_page_limit_or_read_failure_never_publishes_a_partial_digest(self):
        for method in ("keys", "get"):
            kv = FakeKV({"fb:fb_aaaaaaaaaaaa": json.dumps(rep())})

            def fail(*args):
                raise OSError("private")

            setattr(kv, method, fail)
            out, warnings = io.StringIO(), io.StringIO()
            with redirect_stderr(warnings):
                self.assertEqual(F.run(kv, NOW, out=out), (0, ""))
            self.assertEqual(out.getvalue(), "")
            self.assertNotIn("private", warnings.getvalue())
            self.assertNotIn("digest:2026-12-17", kv.d)

    def test_bad_report_does_not_stop_the_run(self):
        kv = FakeKV(
            {
                "fb:fb_cccccccccccc": "{not json",
                "fb:fb_dddddddddddd": json.dumps(
                    rep(
                        ref="fb_dddddddddddd",
                        kind="broken",
                        message="lone \ud83d half",
                        check=None,
                        day="2026-12-17",
                        source="agent",
                    )
                ),
                "fb:fb_aaaaaaaaaaaa": json.dumps(rep()),
                "fb:fb_eeeeeeeeeeee": json.dumps(
                    rep(
                        ref="fb_eeeeeeeeeeee",
                        kind="vote",
                        vote="useful",
                        count=None,
                        message=7,
                        check=None,
                        day="2026-12-17",
                    )
                ),
            }
        )
        settled, text = F.run(
            kv,
            NOW,
            server_data=lambda n: {"checked_at": "2026-12-18T08:00:00Z", "status": {"license": "pass"}},
            lookup=lambda t: None,
            out=io.StringIO(),
        )
        self.assertEqual(settled, 1)
        "x".join([text]).encode("utf-8", "replace")

    def test_digest_lasts_no_longer_than_reports(self):
        src = pathlib.Path(F.__file__).read_text(encoding="utf-8")
        self.assertIn('kv.put(f"digest:{yday}", text, ttl=30 * 86400)', src)


class Storage(unittest.TestCase):
    def test_real_schema_and_rest_sql_share_limits_across_runs(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        schema = pathlib.Path(F.__file__).resolve().parents[1] / "mcp-server/worker/schema.sql"
        db.executescript(schema.read_text(encoding="utf-8"))
        db.row_factory = sqlite3.Row
        db.executemany(
            "INSERT INTO digest_counts VALUES (?, 'http_check|verify|ok|<1s', ?)",
            [("2026-12-17", 7), ("2026-12-10", 8), ("2026-12-18", 99), ("2001-01-01", 2)],
        )
        writes = []

        def send(req, timeout):
            if req.full_url.endswith("/query"):
                self.assertTrue(req.full_url.endswith("/d1/database/abc/query"))
                payload = json.loads(req.data)
                data = [dict(row) for row in db.execute(payload["sql"], payload["params"])]
                result = [{"success": True, "results": data}]
            elif "/d1/database?" in req.full_url:
                result = [{"name": "synthfide-outcomes", "uuid": "abc"}]
            elif req.method == "PUT":
                writes.append(req.full_url)
                result = None
            elif "/keys?" in req.full_url:
                self.assertIn("prefix=fb%3A", req.full_url)
                result = []
            else:
                result = [{"title": F.TITLE, "id": "kv"}]
            return io.BytesIO(json.dumps({"success": True, "result": result}).encode())

        a, b = [F.KV("token", "account", send) for _ in range(2)]
        yesterday, prior = a.usage("2026-12-17", "2026-12-10")
        self.assertEqual([F.rates(x)[0] for x in (yesterday, prior)], [7, 8])
        for i in range(80):
            (a if i % 2 else b).put("fb:report", "x")
        with self.assertRaises(RuntimeError):
            a.put("fb:report", "x")
        self.assertEqual(len(writes), 80)
        for _ in range(10):
            a.put("digest:day", "x")
        with self.assertRaises(RuntimeError):
            b.put("digest:day", "x")
        self.assertEqual(len(writes), 90)
        for _ in range(35):
            a.keys("fb:")
        with self.assertRaises(RuntimeError):
            b.keys("fb:")
        a.expire_counts()
        self.assertIsNotNone(db.execute("SELECT 1 FROM digest_counts WHERE day='2001-01-01'").fetchone())


class SetState(unittest.TestCase):
    def test_a_person_settles_a_report_and_keeps_its_expiry(self):
        kv = FakeKV({"fb:fb_aaaaaaaaaaaa": json.dumps(rep(kind="idea", message="x"))})
        kv.exp["fb:fb_aaaaaaaaaaaa"] = 1799999999
        r = F.set_state(kv, "fb_aaaaaaaaaaaa", "fixed", "Shipped in 0.7.1.", "已在 0.7.1 上线。", NOW)
        self.assertEqual(r["status"], "fixed")
        self.assertEqual(kv.exp["fb:fb_aaaaaaaaaaaa"], 1799999999)
        with self.assertRaises(SystemExit):
            F.set_state(kv, "fb_aaaaaaaaaaaa", "done", "x", "y")
        with self.assertRaises(SystemExit):
            F.set_state(kv, "fb_aaaaaaaaaaaa", "fixed", "only english", " ")
        with self.assertRaises(SystemExit):
            F.set_state(kv, "fb_zzzzzzzzzzzz", "fixed", "a", "b")


if __name__ == "__main__":
    unittest.main()
