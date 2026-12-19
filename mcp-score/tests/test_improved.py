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
    def test_sunday_closes_the_week(self):
        # 2026-12-13 and 2026-12-20 are Sundays
        self.assertEqual(IM.pick(["2026-12-13", "2026-12-20"]), ("2026-12-13", "2026-12-20", "2026-12-14"))

    def test_week_not_over_uses_the_one_before(self):
        self.assertEqual(IM.pick(["2026-12-06", "2026-12-13", "2026-12-16"]), ("2026-12-06", "2026-12-13", "2026-12-07"))

    def test_a_missed_day_uses_the_last_recorded_day_of_that_week(self):
        self.assertEqual(IM.pick(["2026-12-05", "2026-12-12", "2026-12-15"]), ("2026-12-05", "2026-12-12", "2026-12-07"))

    def test_no_list_without_two_weeks(self):
        self.assertIsNone(IM.pick([]))
        self.assertIsNone(IM.pick(["2026-12-13"]))
        self.assertIsNone(IM.pick(["2026-12-01", "2026-12-16"]))  # the week before 12-07 has no record

    def test_no_history_directory(self):
        self.assertEqual(IM.board(None)["servers"], [])


class WhoIsListed(unittest.TestCase):
    def board(self, a, b, titles=None):
        return IM.board(hdir({"2026-12-13": a, "2026-12-20": b}), titles)

    def test_a_rise_from_a_newly_met_check_is_listed(self):
        b = self.board({"x": rec(90, security="miss")}, {"x": rec(95)})
        self.assertEqual(b["week"], "2026-12-14")
        self.assertEqual(b["servers"], [{"name": "x", "title": "", "from": 90, "to": 95, "gain": 5, "checks": ["security"], "rank": 1}])

    def test_a_check_that_only_finished_reading_does_not_count(self):
        b = self.board({"x": rec(90, security="unknown")}, {"x": rec(95)})
        self.assertEqual(b["servers"], [])

    def test_more_points_on_a_partly_met_check_counts(self):
        b = self.board({"x": rec(93, recent="partial:4")}, {"x": rec(96, recent="partial:7")})
        self.assertEqual(b["servers"][0]["checks"], ["recent"])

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
    def sample(self):
        return {"week": "2026-12-14", "from": "2026-12-13", "to": "2026-12-20", "count": 1,
                "servers": [{"name": "io.github.a/<b>", "title": "B<i>", "from": 90, "to": 95, "gain": 5, "checks": ["security"], "rank": 1}]}

    def test_list_page_in_both_languages_with_thanks(self):
        html = BD.improved_page(self.sample(), "../../")
        for w in ("Most improved this week", "本周进步榜", "感谢", "Thank you", "Newly met: Security reporting channel found",
                  "新通过：找到安全问题报告渠道", "+5", "90 → 95", 'href="../../mcp/s/io.github.a/&lt;b&gt;/"', "improved.json"):
            self.assertIn(w, html)
        self.assertNotIn("<i>", html.split("<main", 1)[1])
        self.assertFalse(S.BANNED.search(html.split("<main", 1)[1].split("</main>", 1)[0]))

    def test_empty_and_not_yet(self):
        e = BD.improved_page({"week": "2026-12-14", "from": "a", "to": "b", "count": 0, "servers": []}, "../../")
        self.assertIn("下周一出新一期", e)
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
