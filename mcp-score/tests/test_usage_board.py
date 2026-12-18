"""Private usage page data (usage_board.py, folded by feedback_daily.py): real use told apart from crawlers and our
own checks, returning networks counted from hashes that expire, nothing of it in the public summary."""
import io, json, os, sys, unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import feedback_daily as F
import usage_board as UB

NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)
H = lambda i: f"{i:016x}"  # noqa: E731


class KV:
    def __init__(self, items=None):
        self.d, self.ttl = dict(items or {}), {}

    def keys(self, prefix):
        return [{"name": k} for k in sorted(self.d) if k.startswith(prefix)]

    def get(self, k):
        return self.d.get(k)

    def put(self, k, v, expiration=None, ttl=None):
        self.d[k] = v
        self.ttl[k] = ttl
        self.exp = getattr(self, "exp", {})
        self.exp[k] = expiration

    def delete(self, k):
        self.d.pop(k, None)


def run(kv, board=None):
    out = io.StringIO()
    F.run(kv, NOW, server_data=lambda n: {}, lookup=lambda t: None, out=out, board=board)
    return out.getvalue()


class Rows(unittest.TestCase):
    def test_real_use_leaves_out_crawlers_our_checks_and_browsers(self):
        r = UB.day_row("2026-12-17", {"counts": {
            "check_mcp|verify|ok|<50ms|agent:claude": 6, "check_mcp|-|not_found|<50ms|agent:claude": 2,
            "http_check|-|ok|<50ms|script": 3, "http_check|-|ok|<50ms|bot": 500, "http_check|-|not_found|<50ms|bot": 90,
            "http_check|-|ok|<50ms|self": 40, "http_check|-|ok|<50ms|browser": 7, "check_mcp|-|error|<1s|mcp": 1,
            "mcp_initialize|-|ok|<50ms|agent:cursor": 4, "mcp_initialize|-|ok|<50ms|bot": 30,
            "check_mcp|-|ok|<50ms": 99,  # from before callers were told apart
            "bad key": 5, "a|b|c|d|e|f": 1}, "networks": 3, "returning": 1})
        self.assertEqual(r["uses"], 12)  # 8 claude + 3 script + 1 mcp
        self.assertEqual((r["found"], r["looked"]), (9, 11))  # the error is not a lookup that ran
        self.assertEqual(r["agents"], {"claude": 8})
        self.assertEqual(r["connects"], 4)
        self.assertEqual(r["by_kind"]["bot"], 590)
        self.assertEqual(r["by_kind"]["unknown"], 99)
        self.assertEqual((r["networks"], r["returning"]), (3, 1))

    def test_hashes_must_look_like_hashes(self):
        self.assertEqual(UB.fold_seen([json.dumps({"seen": [H(1), H(1), "203.0.113.0/24", 5, "ABCDEF0123456789"]}), "x", json.dumps([1])]), {H(1)})

    def test_returning(self):
        self.assertEqual(UB.returning({H(1), H(2), H(3)}, [{H(2)}, {H(3), H(9)}]), 2)
        self.assertEqual(UB.returning({H(1)}, []), 0)


class Fold(unittest.TestCase):
    def sig(self, counts=None, seen=(), net="on", fail=0):
        return json.dumps({"counts": counts or {}, "seen": list(seen), "net": net, "fail": fail})

    def test_returning_networks_and_hashes_that_expire(self):
        kv = KV({
            "seen:2026-12-10": json.dumps([H(1)]),  # 7 days before the 17th: still counts
            "seen:2026-12-09": json.dumps([H(2)]),  # 8 days before: does not
            "sig:2026-12-17:a": self.sig({"check_mcp|-|ok|<50ms|script": 2}, [H(1), H(3)]),
            "sig:2026-12-17:b": self.sig({"check_mcp|-|ok|<50ms|script": 1}, [H(2), H(3)]),
        })
        run(kv)
        agg = json.loads(kv.d["agg:2026-12-17"])
        self.assertEqual((agg["networks"], agg["returning"], agg["networks_partial"]), (3, 1, False))
        self.assertEqual(json.loads(kv.d["seen:2026-12-17"]), {"seen": [H(1), H(2), H(3)], "complete": True})
        self.assertEqual(kv.exp["seen:2026-12-17"], UB.hash_end("2026-12-17"))
        self.assertEqual(UB.hash_end("2026-12-17") - UB.hash_end("2026-12-16"), 86400)
        self.assertEqual(datetime.fromtimestamp(UB.hash_end("2026-12-17"), timezone.utc).strftime("%Y-%m-%d %H:%M"), "2026-12-26 00:00")
        self.assertNotIn("seen", agg)  # the long-kept record holds counts only

    def test_a_late_fold_never_extends_a_hash(self):
        late = datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc)
        kv = KV({"sig:2026-12-17:a": self.sig({}, [H(1)])})
        F.run(kv, late, server_data=lambda n: {}, lookup=lambda t: None, out=io.StringIO())
        self.assertNotIn("seen:2026-12-17", kv.d)

    def test_networks_not_counted_are_unknown_not_zero(self):
        kv = KV({"sig:2026-12-17:a": self.sig({"check_mcp|-|ok|<50ms|script": 5}, net="off"),
                 "sig:2026-12-16:a": json.dumps({"counts": {"check_mcp|-|ok|<50ms": 5}})})  # from before networks were counted
        run(kv)
        for d in ("2026-12-16", "2026-12-17"):
            agg = json.loads(kv.d[f"agg:{d}"])
            self.assertIsNone(agg["networks"])
            self.assertIsNone(agg["returning"])

    def test_a_hash_that_failed_marks_the_day_partial(self):
        kv = KV({"sig:2026-12-17:a": self.sig({}, [H(1)], fail=2)})
        run(kv)
        self.assertTrue(json.loads(kv.d["agg:2026-12-17"])["networks_partial"])

    def test_days_fold_in_order_so_yesterday_counts_today(self):
        kv = KV({"sig:2026-12-16:a": self.sig({}, [H(5)]), "sig:2026-12-17:a": self.sig({}, [H(5), H(6)])})
        run(kv)
        self.assertEqual(json.loads(kv.d["agg:2026-12-17"])["returning"], 1)

    def test_page_data_written_and_kept_out_of_the_public_summary(self):
        kv = KV({"sig:2026-12-17:a": self.sig({"check_mcp|-|ok|<50ms|agent:claude": 4, "mcp_initialize|-|ok|<50ms|agent:claude": 2}, [H(1)])})
        public = run(kv, board=lambda: {"npm_week": 42})
        dash = json.loads(kv.d["dash"])
        self.assertEqual(dash["npm_week"], 42)
        self.assertEqual(dash["days"][0]["day"], "2026-12-17")
        self.assertEqual(dash["days"][0]["uses"], 4)
        self.assertEqual(dash["days"][0]["connect_agents"], {"claude": 2})
        self.assertEqual(len(dash["days"]), UB.DAYS)
        self.assertTrue(dash["days"][1]["missing"])
        self.assertNotIn(H(1), kv.d["dash"])
        self.assertNotIn("claude", public)
        self.assertIsNone(kv.ttl["dash"])
        self.assertIn("tool calls counted: 4 ", public)  # connections are not tool calls

    def test_a_batch_written_after_its_day_was_folded_still_counts_once(self):
        kv = KV({"sig:2026-12-17:a": self.sig({"check_mcp|-|ok|<50ms|script": 2}, [H(1)])})
        run(kv)
        kv.d["sig:2026-12-17:b"] = self.sig({"check_mcp|-|ok|<50ms|script": 3}, [H(2)], fail=0)  # late
        run(kv)
        kv.d["sig:2026-12-17:b"] = self.sig({"check_mcp|-|ok|<50ms|script": 4}, [H(2), H(3)])  # written again, with more
        run(kv)
        run(kv)  # and a run with nothing new
        agg = json.loads(kv.d["agg:2026-12-17"])
        self.assertEqual(agg["counts"]["check_mcp|-|ok|<50ms|script"], 6)
        self.assertEqual(agg["networks"], 3)

    def test_returning_says_when_the_days_before_are_not_all_known(self):
        kv = KV({f"seen:2026-12-{d:02d}": json.dumps({"seen": [], "complete": True}) for d in range(10, 17)})
        kv.d["sig:2026-12-17:a"] = self.sig({}, [H(1)])
        run(kv)
        self.assertFalse(json.loads(kv.d["agg:2026-12-17"])["returning_partial"])
        kv2 = KV({f"seen:2026-12-{d:02d}": json.dumps({"seen": [], "complete": True}) for d in range(11, 17)})  # the 10th unknown
        kv2.d["sig:2026-12-17:a"] = self.sig({}, [H(1)])
        run(kv2)
        self.assertTrue(json.loads(kv2.d["agg:2026-12-17"])["returning_partial"])

    def test_a_day_with_one_batch_without_networks_keeps_the_others(self):
        kv = KV({"sig:2026-12-16:a": self.sig({}, [H(7)]), "sig:2026-12-16:b": self.sig({}, net="off"),
                 "sig:2026-12-17:a": self.sig({}, [H(7)])})
        run(kv)
        a16, a17 = json.loads(kv.d["agg:2026-12-16"]), json.loads(kv.d["agg:2026-12-17"])
        self.assertEqual((a16["networks"], a16["networks_partial"]), (1, True))
        self.assertEqual(json.loads(kv.d["seen:2026-12-16"]), {"seen": [H(7)], "complete": False})
        self.assertEqual((a17["returning"], a17["returning_partial"]), (1, True))

    def test_write_failures_are_counted(self):
        kv = KV({"sig:2026-12-17:a": json.dumps({"counts": {}, "seen": [], "net": "on", "fail": 0, "write_fail": 2})})
        run(kv)
        self.assertEqual(json.loads(kv.d["agg:2026-12-17"])["write_fail"], 2)

    def test_a_broken_page_never_stops_the_digest(self):
        kv = KV({"sig:2026-12-17:a": self.sig({"check_mcp|-|ok|<50ms|script": 1}), "agg:2026-12-15": "{not json"})
        def boom():
            raise RuntimeError("db")
        public = run(kv, board=boom)
        self.assertIn("digest:2026-12-17", kv.d)
        self.assertIn("tool calls counted: 1 ", public)
        kv2 = KV({"sig:2026-12-17:a": self.sig({}), "agg:2026-12-15": "{not json"})
        run(kv2)
        self.assertIn("digest:2026-12-17", kv2.d)

    def test_a_board_that_fails_never_stops_the_run(self):
        def broken(url, timeout=None):
            raise OSError("down")
        self.assertEqual(UB.extras(None, opener=broken), {})

    def test_extras_read_what_answers(self):
        class R(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req, timeout=None):
            if "npmjs" in req.full_url:
                return R(json.dumps({"downloads": 17}).encode())
            raise OSError("down")

        class DB:
            def query(self, sql, *p):
                if "GROUP BY" in sql:
                    return [{"d": "2026-12-17", "n": 2}]
                return [{"n": 3}]
        self.assertEqual(UB.extras(DB(), opener=opener, now=NOW), {"npm_week": 17, "reports_by_day": {"2026-12-17": 2}, "claimed": 3, "early_held": 3})


if __name__ == "__main__":
    unittest.main()


class Rules(unittest.TestCase):
    """Rules nobody wrote down until now, checked instead of trusted."""
    ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    def test_python_and_the_endpoint_agree_on_what_is_not_real_use(self):
        ts = open(os.path.join(self.ROOT, "mcp-server", "src", "visits.ts"), encoding="utf-8").read()
        import re
        classes = re.search(r'CLASSES = \[([^\]]+)\]', ts).group(1)
        classes = set(re.findall(r'"([a-z]+)"', classes))
        not_counted = set(re.findall(r'c !== "([a-z]+)"', re.search(r"export const counted = .*", ts).group(0)))
        self.assertEqual(not_counted | {"unknown"}, set(UB.NOT_USERS))
        self.assertTrue(set(UB.NOT_USERS) - {"unknown"} <= classes)

    def test_hashes_end_on_the_same_day_on_both_sides(self):
        import re
        ts = open(os.path.join(self.ROOT, "mcp-server", "src", "worker.ts"), encoding="utf-8").read()
        self.assertEqual(int(re.search(r"export const HASH_DAYS = (\d+);", ts).group(1)), UB.HASH_DAYS)

    def test_our_own_calls_to_the_endpoint_name_themselves(self):
        import re
        wf = os.path.join(self.ROOT, ".github", "workflows")
        for f in os.listdir(wf):
            text = open(os.path.join(wf, f), encoding="utf-8").read()
            if "mcp.synthfide.com" not in text and "workers.dev" not in text:
                continue
            for line in text.splitlines():
                if re.search(r"\bcurl\b", line) and ("$URL" in line or "mcp.synthfide.com" in line) and "-A synthfide" not in line \
                        and "get " not in line.strip()[:4]:
                    self.fail(f"{f}: a call to the endpoint without a synthfide User-Agent: {line.strip()}")
