"""Most improved this week: who is listed, for which week, and what the page and the server page say."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import improved as IM  # noqa: E402
import history as H  # noqa: E402
import score as S  # noqa: E402
import build as BD  # noqa: E402

ALL = {c[0]: "pass" for c in S.CHECKS}


def st(**kw):
    d = dict(ALL)
    d.update(kw)
    return d


def rec(score, rules=S.RULES_VERSION, **status):
    return {"rules": rules, "score": score, "status": st(**status)}


def hdir(days):
    """days: {date: {name: record}} written as the daily history writes them."""
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "snapshots"))
    with open(os.path.join(d, "manifest.jsonl"), "w", encoding="utf-8") as m:
        for day in sorted(days):
            H._write_gz(os.path.join(d, "snapshots", f"{day}.json.gz"), json.dumps({"servers": days[day]}).encode())
            m.write(json.dumps({"date": day}) + "\n")
    return d


class WhichWeek(unittest.TestCase):
    # 2026-12-13 and 2026-12-20 are Sundays
    def test_the_two_sundays_before_the_build_day(self):
        for today in ("2026-12-21", "2026-12-23", "2026-12-27"):  # Monday, Wednesday, and Sunday (its own week is not over)
            self.assertEqual(IM.sundays(today), ("2026-12-13", "2026-12-20", "2026-12-14"), today)
        self.assertEqual(IM.sundays("2026-12-20"), ("2026-12-06", "2026-12-13", "2026-12-07"))

    def test_a_missing_sunday_means_no_list_and_no_stand_in(self):
        d = hdir({"2026-12-12": {"x": rec(90, security="miss")}, "2026-12-13": {"x": rec(90, security="miss")}, "2026-12-19": {"x": rec(99)}})
        b = IM.board(d, today="2026-12-22")
        self.assertEqual((b["week"], b["missing"], b["servers"]), ("2026-12-14", ["2026-12-20"], []))

    def test_old_history_is_not_shown_as_this_week(self):
        d = hdir({"2026-12-06": {"x": rec(90, security="miss")}, "2026-12-13": {"x": rec(95)}})
        self.assertEqual(IM.board(d, today="2026-12-15")["servers"][0]["name"], "x")
        self.assertEqual(IM.board(d, today="2026-12-29")["servers"], [])
        self.assertEqual(IM.board(d, today="2026-12-29")["missing"], ["2026-12-20", "2026-12-27"])

    def test_no_history(self):
        self.assertEqual(IM.board(None)["week"], None)
        b = IM.board(hdir({}), today="2026-12-22")
        self.assertEqual((b["week"], b["missing"]), ("2026-12-14", ["2026-12-13", "2026-12-20"]))

    def test_an_unreadable_sunday_does_not_stop_the_build(self):
        import tempfile
        sys.path.insert(0, os.path.dirname(__file__))
        import test_fixes as TF
        from unittest import mock
        d = hdir({"2026-12-13": {"com.example/demo": rec(80, security="miss")}, "2026-12-20": {"com.example/demo": rec(95)}})
        open(os.path.join(d, "snapshots", "2026-12-20.json.gz"), "wb").write(b"not gzip")
        with tempfile.TemporaryDirectory() as t:
            json.dump([TF.entry()], open(os.path.join(t, "r.json"), "w"))
            json.dump({"com.example/demo": TF.sig()}, open(os.path.join(t, "s.json"), "w"))
            real = IM.board
            with mock.patch.object(IM, "board", lambda h, p: real(h, p, today="2026-12-22")):
                BD.main(os.path.join(t, "r.json"), os.path.join(t, "s.json"), os.path.join(t, "out"), True, history_dir=d)
            b = json.load(open(os.path.join(t, "out", "mcp", "api", "improved.json")))
        self.assertEqual((b["missing"], b["servers"]), (["2026-12-20"], []))

    def test_a_sunday_with_damaged_compressed_data_is_missing(self):
        import gzip
        d = hdir({"2026-12-13": {"x": rec(90, security="miss")}, "2026-12-20": {"x": rec(95)}})
        p = os.path.join(d, "snapshots", "2026-12-20.json.gz")
        raw = bytearray(gzip.compress(b'{"servers": {}}' * 50))
        raw[12:30] = b"\xff" * 18  # header intact, data damaged
        open(p, "wb").write(bytes(raw))
        self.assertEqual(IM.board(d, today="2026-12-22")["missing"], ["2026-12-20"])
        H.context(d, today="2026-12-20")  # the build's other reader skips the day too

    def test_a_listed_day_whose_file_is_gone_counts_as_missing(self):
        d = hdir({"2026-12-13": {"x": rec(90, security="miss")}, "2026-12-20": {"x": rec(95)}})
        os.remove(os.path.join(d, "snapshots", "2026-12-20.json.gz"))
        b = IM.board(d, today="2026-12-22")
        self.assertEqual((b["missing"], b["servers"]), (["2026-12-20"], []))
        html = BD.improved_page(b, "../../")
        self.assertIn("这一期需要 2026-12-20 的每日记录", html)
        self.assertNotIn("没有服务器符合上榜条件", html)


class WhoIsListed(unittest.TestCase):
    def board(self, a, b, titles=None):
        return IM.board(hdir({"2026-12-13": a, "2026-12-20": b}), titles, today="2026-12-22")

    def test_a_rise_from_a_newly_met_check_is_listed(self):
        b = self.board({"x": rec(90, security="miss")}, {"x": rec(95)})
        self.assertEqual(b["week"], "2026-12-14")
        self.assertEqual(b["servers"], [{"name": "x", "title": "", "from": 90, "to": 95, "gain": 5, "checks": ["security"], "improved": [], "rank": 1}])

    def test_a_check_that_only_finished_reading_does_not_count(self):
        b = self.board({"x": rec(90, security="unknown")}, {"x": rec(95)})
        self.assertEqual(b["servers"], [])

    def test_dated_maintenance_checks_do_not_count(self):
        # a push date read again after a failed read raises "recent" with no step by the project
        for a, z in (({"recent": "partial:4"}, {"recent": "partial:7"}), ({"recent": "partial:7"}, {})):
            b = self.board({"x": rec(93, **a)}, {"x": rec(97, **z)})
            self.assertEqual(b["servers"], [], a)
        # active rests on the Registry status and the archive flag, which the project sets
        self.assertEqual(self.board({"x": rec(95, active="miss")}, {"x": rec(100)})["servers"][0]["checks"], ["active"])

    def test_an_earlier_record_with_a_check_still_pending_is_not_compared(self):
        b = self.board({"x": rec(81, ownership="miss", docs="unknown", setup="unknown")}, {"x": rec(100)})
        self.assertEqual(b["servers"], [])

    def test_more_points_reads_as_such(self):
        a, b = IM.better({"license": "partial:2"}, {"license": "partial:4"})
        self.assertEqual((a, b), ([], ["license"]))

    def test_no_rise_no_listing(self):
        b = self.board({"x": rec(95, security="miss"), "y": rec(95)}, {"x": rec(95), "y": rec(90, license="miss")})
        self.assertEqual(b["servers"], [])

    def test_other_rules_or_missing_records_are_not_compared(self):
        b = self.board({"x": rec(80, rules="1.0", security="miss"), "z": rec(70, security="miss")},
                       {"x": rec(95), "y": rec(95)})
        self.assertEqual(b["servers"], [])

    def test_order_rank_and_only_servers_with_a_page(self):
        a = {"a": rec(80, security="miss", license="miss"), "b": rec(85, security="miss"), "c": rec(85, security="miss"), "gone": rec(50, docs="miss")}
        b = {"a": rec(90), "b": rec(90), "c": rec(90), "gone": rec(60)}
        out = self.board(a, b, {"a": "A", "b": "B", "c": "C"})
        self.assertEqual([(x["name"], x["rank"], x["gain"]) for x in out["servers"]], [("a", 1, 10), ("b", 2, 5), ("c", 3, 5)])
        self.assertEqual(out["servers"][0]["title"], "A")
        self.assertEqual(out["count"], 3)

    def test_top_twenty_and_the_full_count(self):
        a = {f"s{i:02}": rec(50, security="miss") for i in range(25)}
        b = {f"s{i:02}": rec(60) for i in range(25)}
        out = self.board(a, b)
        self.assertEqual((len(out["servers"]), out["count"]), (20, 25))


class Pages(unittest.TestCase):
    def board(self, a, b, titles=None):
        return IM.board(hdir({"2026-12-13": a, "2026-12-20": b}), titles, today="2026-12-22")

    def sample(self):
        return {"week": "2026-12-14", "from": "2026-12-13", "to": "2026-12-20", "count": 1, "missing": [],
                "servers": [{"name": "io.github.a/<b>", "title": "B<i>", "from": 90, "to": 95, "gain": 5, "checks": ["security"], "rank": 1}]}

    def test_list_page_in_both_languages_with_thanks(self):
        html = BD.improved_page(self.sample(), "../../")
        for w in ("Most improved this week", "本周进步榜", "感谢", "Thank you", "Newly met: Security reporting channel found",
                  "新通过：找到安全问题报告渠道", "+5", "90 → 95", 'href="../../mcp/s/io.github.a/&lt;b&gt;/"', "improved.json"):
            self.assertIn(w, html)
        self.assertNotIn("<i>", html.split("<main", 1)[1])
        self.assertFalse(S.BANNED.search(html.split("<main", 1)[1].split("</main>", 1)[0]))

    def test_today_has_no_say_in_who_is_listed(self):
        # a server whose score is not published today stays listed when it has a page
        b = self.board({"x": rec(80, security="miss")}, {"x": rec(95)}, {"x": "X"})
        self.assertEqual(b["servers"][0]["title"], "X")

    def test_partly_met_reads_as_more_points(self):
        html = BD.improved_page({"week": "2026-12-14", "from": "a", "to": "b", "count": 1, "missing": [],
                                 "servers": [{"name": "n", "title": "", "from": 93, "to": 96, "gain": 3, "checks": [], "improved": ["recent"], "rank": 1}]}, "../../")
        self.assertIn("得分提高：近期有维护记录", html)
        self.assertNotIn("新通过", html.split("<main", 1)[1].split("登上下周", 1)[0])

    def test_empty_and_not_yet(self):
        e = BD.improved_page({"week": "2026-12-14", "from": "a", "to": "b", "count": 0, "missing": [], "servers": []}, "../../")
        self.assertIn("没有服务器符合上榜条件", e)
        m = BD.improved_page(IM.empty("2026-12-14", "2026-12-13", "2026-12-20", ["2026-12-20"]), "../../")
        self.assertIn("这一期需要 2026-12-20 的每日记录", m)
        n = BD.improved_page(IM.board(None), "../../")
        self.assertIn("两整周", n)
        self.assertIn("two full weeks", n)

    def test_server_page_shows_its_place(self):
        sys.path.insert(0, os.path.dirname(__file__))
        from test_server_page import server
        html = BD.server_page(server(improved={"week": "2026-12-14", "rank": 3, "gain": 7}), "../../../../")
        self.assertIn("本周进步榜第 3 名，+7 分", html)
        self.assertIn("Most improved this week: No. 3, +7", html)
        self.assertIn('href="../../../../mcp/improved/"', html)
        self.assertNotIn("impchip", BD.server_page(server(), "../../../../"))


if __name__ == "__main__":
    unittest.main()


class ReadingAloneListsNobody(unittest.TestCase):
    def test_only_registry_servers_are_on_the_list(self):
        import tempfile
        sys.path.insert(0, os.path.dirname(__file__))
        import test_fixes as TF
        d = hdir({"2026-12-13": {"com.example/demo": rec(80, security="miss"), "github.com/a/b": rec(50, security="miss")},
                  "2026-12-20": {"com.example/demo": rec(95), "github.com/a/b": rec(95)}})
        listed = TF.entry(name="github.com/a/b")
        listed["_meta"]["com.synthfide/listing"] = {"sources": [{"id": "mcpso", "url": "https://mcp.so/x"}]}
        with tempfile.TemporaryDirectory() as t:
            json.dump([TF.entry(), listed], open(os.path.join(t, "r.json"), "w"))
            json.dump({"com.example/demo": TF.sig(), "github.com/a/b": TF.sig()}, open(os.path.join(t, "s.json"), "w"))
            from unittest import mock
            real = IM.board
            with mock.patch.object(IM, "board", lambda h, p: real(h, p, today="2026-12-22")):
                BD.main(os.path.join(t, "r.json"), os.path.join(t, "s.json"), os.path.join(t, "out"), True, history_dir=d)
            b = json.load(open(os.path.join(t, "out", "mcp", "api", "improved.json")))
        self.assertEqual([x["name"] for x in b["servers"]], ["com.example/demo"])

    def test_a_package_not_read_leaves_its_checks_pending(self):
        # npm could declare the license and carry releases; while it is not read those checks wait, they are not "not met"
        sys.path.insert(0, os.path.dirname(__file__))
        import test_fixes as TF
        s = TF.sig()
        s["packages"][0]["exists"] = "unknown"
        st = S.evaluate(TF.entry(), s)["status"]
        self.assertEqual((st["license"], st["versions"]), ("unknown", "unknown"))
