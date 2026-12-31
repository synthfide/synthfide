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
    d = unittest.enterModuleContext(tempfile.TemporaryDirectory())
    os.makedirs(os.path.join(d, "snapshots"))
    with open(os.path.join(d, "manifest.jsonl"), "w", encoding="utf-8") as m:
        for day in sorted(days):
            H._write_gz(os.path.join(d, "snapshots", f"{day}.json.gz"), json.dumps({"servers": days[day]}).encode())
            m.write(json.dumps({"date": day}) + "\n")
    return d


class WhichWeek(unittest.TestCase):
    # 2026-12-13 and 2026-12-20 are Sundays
    def test_the_two_sundays_before_the_build_day(self):
        for today in (
            "2026-12-21",
            "2026-12-23",
            "2026-12-27",
        ):  # Monday, Wednesday, and Sunday (its own week is not over)
            self.assertEqual(IM.sundays(today), ("2026-12-13", "2026-12-20", "2026-12-14"), today)
        self.assertEqual(IM.sundays("2026-12-20"), ("2026-12-06", "2026-12-13", "2026-12-07"))

    def test_a_missing_sunday_means_no_list_and_no_stand_in(self):
        d = hdir(
            {
                "2026-12-12": {"x": rec(90, security="miss")},
                "2026-12-13": {"x": rec(90, security="miss")},
                "2026-12-19": {"x": rec(99)},
            }
        )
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

        d = hdir(
            {"2026-12-13": {"com.example/demo": rec(80, security="miss")}, "2026-12-20": {"com.example/demo": rec(95)}}
        )
        open(os.path.join(d, "snapshots", "2026-12-20.json.gz"), "wb").write(b"not gzip")
        with tempfile.TemporaryDirectory() as t:
            json.dump([TF.entry()], open(os.path.join(t, "r.json"), "w"))
            json.dump({"com.example/demo": TF.sig()}, open(os.path.join(t, "s.json"), "w"))
            real = IM.board
            with mock.patch.object(IM, "board", lambda h, p: real(h, p, today="2026-12-22")):
                BD.main(
                    os.path.join(t, "r.json"), os.path.join(t, "s.json"), os.path.join(t, "out"), True, history_dir=d
                )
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
        self.assertEqual(
            b["servers"],
            [
                {
                    "name": "x",
                    "title": "",
                    "from": 90,
                    "to": 95,
                    "gain": 5,
                    "checks": ["security"],
                    "improved": [],
                    "rank": 1,
                }
            ],
        )

    def test_a_check_that_only_finished_reading_does_not_count(self):
        b = self.board({"x": rec(90, security="unknown")}, {"x": rec(95)})
        self.assertEqual(b["servers"], [])

    def test_dated_maintenance_checks_do_not_count(self):
        # a push date read again after a failed read raises "recent" with no step by the project
        for a, z in (({"recent": "partial:4"}, {"recent": "partial:7"}), ({"recent": "partial:7"}, {})):
            b = self.board({"x": rec(93, **a)}, {"x": rec(97, **z)})
            self.assertEqual(b["servers"], [], a)
        # active also turns met when an archived repository disappears
        self.assertEqual(self.board({"x": rec(95, active="miss")}, {"x": rec(100)})["servers"], [])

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
        b = self.board(
            {"x": rec(80, rules="1.0", security="miss"), "z": rec(70, security="miss")}, {"x": rec(95), "y": rec(95)}
        )
        self.assertEqual(b["servers"], [])

    def test_order_rank_and_only_servers_with_a_page(self):
        a = {
            "a": rec(80, security="miss", license="miss"),
            "b": rec(85, security="miss"),
            "c": rec(85, security="miss"),
            "gone": rec(50, docs="miss"),
        }
        b = {"a": rec(90), "b": rec(90), "c": rec(90), "gone": rec(60)}
        out = self.board(a, b, {"a": "A", "b": "B", "c": "C"})
        self.assertEqual(
            [(x["name"], x["rank"], x["gain"]) for x in out["servers"]], [("a", 1, 10), ("b", 2, 5), ("c", 3, 5)]
        )
        self.assertEqual(out["servers"][0]["title"], "A")
        self.assertEqual(out["count"], 3)

    def test_top_twenty_and_the_full_count(self):
        a = {f"s{i:02}": rec(50, security="miss") for i in range(25)}
        b = {f"s{i:02}": rec(60) for i in range(25)}
        out = self.board(a, b)
        self.assertEqual((len(out["servers"]), out["count"]), (20, 25))


class Improvements(unittest.TestCase):
    def test_disappearing_repository_does_not_restore_activity(self):
        name = "github.com/tinybirdco/mcp-tinybird"
        common = dict(namespace="miss", ownership="na", docs="miss", security="miss", setup="miss", version_match="na")
        before = rec(39, **common, active="miss", recent="partial:4")
        after = rec(8, **common, source_link="miss", license="miss", versions="miss", distribution="miss", recent=S.U)
        for row in (before, after):
            row.update(repository="https://" + name, registry_status=None)
        d = hdir({"2026-12-18": {name: before}, "2026-12-19": {name: after}})
        self.assertEqual(IM.records(d), {})

    def test_activity_needs_confirmation_even_when_the_score_rises(self):
        before = {
            n: dict(rec(95, active="miss"), registry_status=s)
            for n, s in (("restored", "deprecated"), ("uncertain", "active"), ("missing", None))
        }
        after = {n: dict(rec(100), registry_status="active") for n in before}
        rows = IM.records(hdir({"2026-12-18": before, "2026-12-19": after}))
        self.assertEqual(set(rows), {"restored"})
        self.assertEqual(rows["restored"][0]["checks"], ["active"])

    def test_newly_applicable_version_match_raises_score_and_can_raise_tier(self):
        names = ("ai.voxell/vciy", "io.github.useballast/ballast-mcp")
        before = {n: rec(94, security="miss", version_match="na") for n in names}
        after = {n: rec(95, security="miss") for n in names}
        before["promoted"] = rec(89, docs="miss", version_match="na")
        after["promoted"] = rec(90, docs="miss")
        before["pending"] = rec(89, docs="miss", version_match=S.U)
        after["pending"] = rec(90, docs="miss")
        rows = IM.records(hdir({"2026-12-18": before, "2026-12-19": after}))
        gain = {"date": "2026-12-19", "checks": ["version_match"], "improved": [], "from": 94, "to": 95}
        expected = {n: [gain] for n in names}
        expected["promoted"] = [{**gain, "from": 89, "to": 90, "tier_from": "silver", "tier_to": "gold"}]
        self.assertEqual(rows, expected)

    def test_group_by_day_keep_only_gains_even_on_a_mixed_day(self):
        d = hdir(
            {
                "2026-12-01": {"x": rec(85, security="miss", license="miss", versions="miss")},
                "2026-12-02": {"x": rec(95, versions="miss")},
                "2026-12-03": {"x": rec(85, docs="miss", license="miss")},
                "2026-12-04": {"x": rec(80, docs="miss", license="miss", security="miss")},
            }
        )
        self.assertEqual(
            IM.records(d),
            {
                "x": [
                    {"date": "2026-12-03", "checks": ["versions"], "improved": []},
                    {
                        "date": "2026-12-02",
                        "checks": ["license", "security"],
                        "improved": [],
                        "from": 85,
                        "to": 95,
                        "tier_from": "silver",
                        "tier_to": "gold",
                    },
                ]
            },
        )

    def test_pending_no_gain_missing_or_different_rules_never_count_as_fixes(self):
        before = {
            "pending": rec(99, docs=S.U),
            "na": rec(100, version_match="na"),
            "old": rec(90, rules="1.0", docs="miss"),
            "none": rec(None, docs="miss"),
            "gone": rec(90, docs="miss"),
        }
        after = {n: rec(100) for n in ("pending", "na", "old", "none", "new")}
        after["gap"] = rec(95, license="miss")
        d = hdir({"2026-12-01": before, "2026-12-02": after, "2026-12-04": {"gap": rec(100)}})
        self.assertEqual(IM.records(d), {})
        with open(os.path.join(d, "snapshots", "2026-12-02.json.gz"), "wb") as f:
            f.write(b"unreadable")
        self.assertEqual(IM.records(d), {})

    def test_partial_gain_and_diamond_without_score_change(self):
        from datetime import date, timedelta

        days = {
            (date(2026, 10, 1) + timedelta(days=i)).isoformat(): {
                "x": rec(100),
                "y": rec(100, rules="1.0" if i < 4 else S.RULES_VERSION),
            }
            for i in range(32)
        }
        days["2026-10-01"]["z"] = rec(94, recent="partial:4")
        days["2026-10-02"]["z"] = rec(97, recent="partial:7")
        rows = IM.records(hdir(days))
        self.assertNotIn("y", rows)
        self.assertEqual(
            rows["x"],
            [{"date": "2026-10-30", "checks": [], "improved": [], "tier_from": "platinum", "tier_to": "diamond"}],
        )
        self.assertEqual(
            rows["z"], [{"date": "2026-10-02", "checks": [], "improved": ["recent"], "from": 94, "to": 97}]
        )
        for n, en, zh in (
            ("x", "Platinum · Nebula → Diamond · Galaxy", "铂金 · 星云 → 钻石 · 银河"),
            ("z", "More points earned", "得分提高的检查"),
        ):
            html = BD.improvements_html({"name": n, "improvements": rows[n]})
            self.assertIn(en, html)
            self.assertIn(zh, html)

    def test_directory_server_has_a_card_but_no_claim_button(self):
        n = "github.com/a/b"
        rows = IM.records(hdir({"2026-12-01": {n: rec(90, docs="miss")}, "2026-12-02": {n: rec(100)}}))
        html = BD.improvements_html({"name": n, "listed_in": [{"id": "mcpso"}], "improvements": rows[n]})
        self.assertIn("90 → 100", html)
        self.assertNotIn("share-improvement", html)

    def test_build_keeps_history_and_copies_only_latest_improvement(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import test_fixes as TF
        from pathlib import Path

        n = "com.example/demo"
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)
            (p / "snapshots").mkdir()
            (p / "reg").write_text(json.dumps([TF.entry()]))
            (p / "sig").write_text(json.dumps({n: TF.sig()}))
            api = p / "out/mcp/api/com.example/demo.json"
            page = p / "out/mcp/s/com.example/demo/index.html"

            def build():
                BD.main(p / "reg", p / "sig", p / "out", True, history_dir=t)
                return json.loads(api.read_text(encoding="utf-8")), page.read_text(encoding="utf-8")

            data, html = build()
            self.assertEqual(data["improvements"], [])
            self.assertNotIn('id="improvements"', html)
            paths = set((p / "out").rglob("*"))
            prev, last = {}, None
            for i in range(17):
                day = f"2026-12-{i + 1:02}"
                cur = {n: rec(95, security="miss") if i % 2 == 0 else rec(100)}
                last = H.commit(t, day, S.RULES_VERSION, cur, H.diff(prev, cur, day), last)
                prev = cur
            data, html = build()
            self.assertEqual(set((p / "out").rglob("*")), paths)
            self.assertEqual(len(data["improvements"]), 8)
            self.assertEqual(len(data["history"]), 12)
            self.assertIn("100 → 95", html.split('id="improvements"')[1].split("Change history")[1])
            card = html.split('id="improvements"')[1].split('id="share-improvement"')[0]
            self.assertNotIn("100 → 95", card)
            for word in (
                "改进记录",
                "Improvement history",
                "找到安全问题报告渠道",
                "Security reporting channel found",
                "95 → 100",
                "Gold · Sun → Platinum · Nebula",
                "黄金 · 太阳 → 铂金 · 星云",
                "更早的改进",
                "2026-12-02",
            ):
                self.assertIn(word, card)
            self.assertIn('id="share-improvement" hidden', html)
            for lang in ("en", "zh-CN"):
                text = html.split(f'id="progress-{lang}">')[1].split("</span>")[0]
                self.assertIn("2026-12-16", text)
                self.assertNotIn("2026-12-02", text)
            self.assertNotIn('id="share-improvement" hidden', BD.improvements_html(dict(data, claim=True)))


class Pages(unittest.TestCase):
    def board(self, a, b, titles=None):
        return IM.board(hdir({"2026-12-13": a, "2026-12-20": b}), titles, today="2026-12-22")

    def sample(self):
        return {
            "week": "2026-12-14",
            "from": "2026-12-13",
            "to": "2026-12-20",
            "count": 1,
            "missing": [],
            "servers": [
                {
                    "name": "io.github.a/<b>",
                    "title": "B<i>",
                    "from": 90,
                    "to": 95,
                    "gain": 5,
                    "checks": ["security"],
                    "rank": 1,
                }
            ],
        }

    def test_list_page_in_both_languages_with_thanks(self):
        html = BD.improved_page(self.sample(), "../../")
        for w in (
            "Most improved this week",
            "本周进步榜",
            "感谢",
            "Thank you",
            "Newly met: Security reporting channel found",
            "新通过：找到安全问题报告渠道",
            "+5",
            "90 → 95",
            'href="../../mcp/s/io.github.a/&lt;b&gt;/"',
            "improved.json",
        ):
            self.assertIn(w, html)
        self.assertNotIn("<i>", html.split("<main", 1)[1])
        self.assertFalse(S.BANNED.search(html.split("<main", 1)[1].split("</main>", 1)[0]))

    def test_today_has_no_say_in_who_is_listed(self):
        # a server whose score is not published today stays listed when it has a page
        b = self.board({"x": rec(80, security="miss")}, {"x": rec(95)}, {"x": "X"})
        self.assertEqual(b["servers"][0]["title"], "X")

    def test_partly_met_reads_as_more_points(self):
        html = BD.improved_page(
            {
                "week": "2026-12-14",
                "from": "a",
                "to": "b",
                "count": 1,
                "missing": [],
                "servers": [
                    {
                        "name": "n",
                        "title": "",
                        "from": 93,
                        "to": 96,
                        "gain": 3,
                        "checks": [],
                        "improved": ["recent"],
                        "rank": 1,
                    }
                ],
            },
            "../../",
        )
        self.assertIn("得分提高：近期有维护记录", html)
        self.assertNotIn("新通过", html.split("<main", 1)[1].split("登上下周", 1)[0])

    def test_empty_and_not_yet(self):
        e = BD.improved_page(
            {"week": "2026-12-14", "from": "a", "to": "b", "count": 0, "missing": [], "servers": []}, "../../"
        )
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

        d = hdir(
            {
                "2026-12-13": {
                    "com.example/demo": rec(80, security="miss"),
                    "github.com/a/b": rec(50, security="miss"),
                },
                "2026-12-20": {"com.example/demo": rec(95), "github.com/a/b": rec(95)},
            }
        )
        listed = TF.entry(name="github.com/a/b")
        listed["_meta"]["com.synthfide/listing"] = {"sources": [{"id": "mcpso", "url": "https://mcp.so/x"}]}
        with tempfile.TemporaryDirectory() as t:
            json.dump([TF.entry(), listed], open(os.path.join(t, "r.json"), "w"))
            json.dump({"com.example/demo": TF.sig(), "github.com/a/b": TF.sig()}, open(os.path.join(t, "s.json"), "w"))
            from unittest import mock

            real = IM.board
            with mock.patch.object(IM, "board", lambda h, p: real(h, p, today="2026-12-22")):
                BD.main(
                    os.path.join(t, "r.json"), os.path.join(t, "s.json"), os.path.join(t, "out"), True, history_dir=d
                )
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
