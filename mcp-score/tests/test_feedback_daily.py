import pathlib
"""The daily feedback run: settles what a program can settle, folds usage counts, keeps report text out of the public summary."""
import io, json, os, sys, unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import feedback_daily as F


class FakeKV:
    def __init__(self, items=None):
        self.d = dict(items or {})
        self.exp = {}

    def keys(self, prefix):
        return [{"name": k, **({"expiration": self.exp[k]} if k in self.exp else {})} for k in sorted(self.d) if k.startswith(prefix)]

    def get(self, k):
        return self.d.get(k)

    def put(self, k, v, expiration=None, ttl=None):
        self.d[k] = v
        if expiration:
            self.exp[k] = expiration

    def delete(self, k):
        self.d.pop(k, None)


NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)


def rep(**kw):
    r = {"ref": "fb_aaaaaaaaaaaa", "created": "2026-12-17T10:00:00.000Z", "updated": "2026-12-17T10:00:00.000Z", "day": "2026-12-17",
         "source": "web", "kind": "wrong_data", "count": 1, "lang": "en", "status": "received", "server": "io.github.a/b", "check": "license", "check_status": "miss"}
    r.update(kw)
    return r


class Settle(unittest.TestCase):
    def test_changed_check_is_answered_with_both_states(self):
        st, note = F.settle(rep(), "2026-12-18", lambda n: {"checked_at": "2026-12-18T08:00:00Z", "status": {"license": "pass"}}, lambda t: None)
        self.assertEqual(st, "rechecked")
        self.assertIn("is now met", note["en"])
        self.assertIn("已满足", note["zh"])

    def test_unchanged_check_says_so_with_evidence(self):
        st, note = F.settle(rep(), "", lambda n: {"checked_at": "2026-12-18T08:00:00Z", "status": {"license": "miss"}, "evidence": {"license": {"en": "no LICENSE file", "zh": "没有 LICENSE 文件"}}}, lambda t: None)
        self.assertEqual(st, "unchanged")
        self.assertIn("no LICENSE file", note["en"])

    def test_agent_report_without_the_old_state_gets_a_neutral_answer(self):
        st, note = F.settle(rep(check_status=None), "", lambda n: {"checked_at": "2026-12-18T08:00:00Z", "status": {"license": "pass"}}, lambda t: None)
        self.assertEqual(st, "rechecked")
        self.assertNotIn("when you reported", note["en"])

    def test_waits_until_the_evidence_is_read_again(self):
        self.assertIsNone(F.settle(rep(), "", lambda n: {"checked_at": "2026-12-17T09:00:00Z", "status": {"license": "pass"}}, lambda t: None))
        self.assertIsNone(F.settle(rep(), "", lambda n: None, lambda t: None))

    def test_only_received_reports_and_known_checks(self):
        self.assertIsNone(F.settle(rep(status="fixed"), "", lambda n: {"checked_at": "2027", "status": {}}, lambda t: None))
        self.assertIsNone(F.settle(rep(check="nope"), "", lambda n: {"checked_at": "2027", "status": {}}, lambda t: None))
        self.assertIsNone(F.settle(rep(kind="idea", message="x"), "", lambda n: {"checked_at": "2027", "status": {}}, lambda t: None))

    def test_add_request_answered_once_it_can_be_looked_up(self):
        r = rep(kind="add_request", target="@x/y", server=None, check=None)
        self.assertIsNone(F.settle(r, "", lambda n: None, lambda t: {"status": "unscored", "name": "io.github.x/y"}))
        st, note = F.settle(r, "", lambda n: None, lambda t: {"status": "scored", "name": "io.github.x/y", "page": "https://synthfide.com/mcp/s/io.github.x/y/"})
        self.assertEqual(st, "now_listed")
        self.assertIn("https://synthfide.com/mcp/s/io.github.x/y/", note["zh"])


class Run(unittest.TestCase):
    def test_full_run(self):
        kv = FakeKV({
            "fb:fb_aaaaaaaaaaaa": json.dumps(rep()),
            "fb:fb_bbbbbbbbbbbb": json.dumps(rep(ref="fb_bbbbbbbbbbbb", kind="broken", message="SECRET-LOOKING user text", check=None, day="2026-12-17", source="agent", impact="workaround")),
            "sig:2026-12-17:a": json.dumps({"counts": {"check_mcp|verify|ok|<50ms": 3, "check_mcp|-|not_found|<50ms": 1}, "missing": {"@x/y": 1}}),
            "sig:2026-12-17:b": json.dumps({"counts": {"check_mcp|verify|ok|<50ms": 2}, "missing": {}}),
            "sig:2026-12-18:c": json.dumps({"counts": {"check_mcp|verify|ok|<50ms": 9}}),
        })
        kv.exp["fb:fb_aaaaaaaaaaaa"] = 1799999999
        out = io.StringIO()
        settled, text = F.run(kv, NOW, server_data=lambda n: {"checked_at": "2026-12-18T08:00:00Z", "status": {"license": "pass"}}, lookup=lambda t: None, out=out)
        self.assertEqual(settled, 1)
        self.assertEqual(json.loads(kv.d["fb:fb_aaaaaaaaaaaa"])["status"], "rechecked")
        self.assertEqual(kv.exp["fb:fb_aaaaaaaaaaaa"], 1799999999)  # keeps its original expiry
        agg = json.loads(kv.d["agg:2026-12-17"])
        self.assertEqual(agg["counts"]["check_mcp|verify|ok|<50ms"], 5)
        self.assertNotIn("sig:2026-12-17:a", kv.d)
        self.assertIn("sig:2026-12-18:c", kv.d)  # today's batches wait for tomorrow
        self.assertIn("verify: 5", text)
        self.assertIn("SECRET-LOOKING user text", text)
        self.assertNotIn("@x/y", text)  # names that were looked up are never kept, even from old batches
        self.assertNotIn("SECRET-LOOKING", out.getvalue())  # report text never reaches the public summary
        self.assertIn("digest:2026-12-17", kv.d)

    def test_rerun_after_a_stop_does_not_count_twice(self):
        # review finding: the fold used to add to agg and then delete batches; a stop in between counted them twice
        kv = FakeKV({"agg:2026-12-17": json.dumps({"counts": {"x|-|ok|<50ms": 5}}),
                     "sig:2026-12-17:left": json.dumps({"counts": {"x|-|ok|<50ms": 2}})})
        F.run(kv, NOW, server_data=lambda n: None, lookup=lambda t: None, out=io.StringIO())
        self.assertEqual(json.loads(kv.d["agg:2026-12-17"])["counts"]["x|-|ok|<50ms"], 5)
        self.assertNotIn("sig:2026-12-17:left", kv.d)

    def test_bad_report_does_not_stop_the_run(self):
        kv = FakeKV({"fb:fb_cccccccccccc": "{not json", "fb:fb_dddddddddddd": json.dumps(rep(ref="fb_dddddddddddd", kind="broken", message="lone \ud83d half", check=None, day="2026-12-17", source="agent")),
                     "fb:fb_aaaaaaaaaaaa": json.dumps(rep()),
                     "fb:fb_eeeeeeeeeeee": json.dumps(rep(ref="fb_eeeeeeeeeeee", kind="vote", vote="useful", count=None, message=7, check=None, day="2026-12-17"))})
        settled, text = F.run(kv, NOW, server_data=lambda n: {"checked_at": "2026-12-18T08:00:00Z", "status": {"license": "pass"}}, lookup=lambda t: None, out=io.StringIO())
        self.assertEqual(settled, 1)
        "x".join([text]).encode("utf-8", "replace")

    def test_digest_lasts_no_longer_than_reports(self):
        src = pathlib.Path(F.__file__).read_text(encoding="utf-8")
        self.assertIn('kv.put(f"digest:{yday}", text, ttl=30 * 86400)', src)

    def test_fold_survives_bad_batches(self):
        self.assertEqual(F.fold([None, "{", json.dumps({"counts": {"a|b|ok|<1s": "x"}})]), {"counts": {}})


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
