"""Daily checks of network addresses: what counts as an answer, the 30-day record, days that are set aside, and what
the server page says."""
import http.client
import os
import socket
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import before_install as BI  # noqa: E402
import score as S  # noqa: E402
import tool_list as TL  # noqa: E402
import uptime as UP  # noqa: E402

Z = lambda en, zh: zh  # noqa: E731
E = lambda en, zh: en  # noqa: E731
START = TL.calendar.timegm((2027, 1, 10, 4, 0, 0))
DAY = "2027-01-10"
MCP = ("application/json", b'{"jsonrpc":"2.0","id":1,"error":{"code":-32600,"message":"no"}}')


def entry(host, name=None):
    dom = ".".join(host.split(".")[-2:])
    return {"server": {"name": name or f"{'.'.join(reversed(dom.split('.')))}/{host.split('.')[0]}", "version": "1",
                       "remotes": [{"type": "streamable-http", "url": f"https://{host}/mcp"}]}}


def key(host):
    return TL.key_of(f"https://{host}/mcp")


class Net:
    """answers: {host: [answer to each attempt]}; an answer is (status, kind, body[, headers]) or an exception."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, url, body, headers, method="POST"):
        host = url.split("/")[2]
        self.calls.append((host, method, headers, body))
        if method == "DELETE":
            return 200, "", b"", {}
        n = sum(1 for h, m, *_ in self.calls if h == host and m == "POST") - 1
        a = self.answers[host][min(n, len(self.answers[host]) - 1)]
        if isinstance(a, Exception):
            raise a
        return (*a[:3], a[3] if len(a) > 3 else {})


class Clock:
    def __init__(self, t=START):
        self.t = t

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def go(answers, doc=None, tools=None, refs=(True, True, True), start=START):
    net, clock, rounds = Net(answers), Clock(start), iter(refs)
    out, fig = UP.run([entry(h) for h in answers], doc or UP.empty(), tools, workers=1, send=net, clock=clock, sleep=clock.sleep,
                      references=lambda: next(rounds))
    UP.check_state(out)
    return out, fig, net, clock


def last(doc, host):
    return (doc["servers"].get(key(host)) or [None, "-"])[1][-1]


class Answers(unittest.TestCase):
    def test_what_counts(self):
        html = ("text/html", b"<html>")
        for status, (kind, data), want in [(200, MCP, "1"), (400, MCP, "1"), (404, MCP, "1"), (200, ("text/event-stream", b""), "1"), (401, html, "1"), (402, html, "1"),
                                           (429, html, "1"), (403, html, "?"), (404, html, "?"), (302, html, "?"), (200, html, "?"),
                                           (500, MCP, "0"), (503, html, "0"), (410, html, "0"),
                                           (200, ("application/json", b"{" + b" " * UP.PEEK), "1"), (200, ("application/json", b"{}"), "?")]:
            self.assertEqual(UP.judge(status, kind, data), want, (status, kind))

    def test_trouble_on_our_side_is_never_a_failure_of_theirs(self):
        for ex, want in [(socket.gaierror(socket.EAI_NONAME, "x"), "0"), (socket.gaierror(socket.EAI_AGAIN, "x"), "?"), (TimeoutError(), "0"),
                         (OSError("name lookups busy"), "?"), (OSError(101, "Network is unreachable"), "?"), (OSError("name lookup out of time"), "?"), (TL.NonPublicAddress("x"), "?"),
                         (ConnectionRefusedError(), "0"), (http.client.RemoteDisconnected("x"), "0")]:
            self.assertEqual(UP.failed(ex), want, ex)


class Run(unittest.TestCase):
    def test_a_failure_needs_two_attempts_ten_minutes_apart(self):
        down, page = TimeoutError(), (404, "text/html", b"")
        out, fig, net, clock = go({"a.up.com": [(200, *MCP)], "a.back.com": [down, (200, *MCP)], "a.down.com": [down],
                                   "a.blocked.com": [(403, "text/html", b"")], "a.gone.com": [page], "a.mixed.com": [down, page]})
        self.assertEqual({h: last(out, h) for h in net.answers},
                         {"a.up.com": "1", "a.back.com": "1", "a.down.com": "0", "a.blocked.com": "?", "a.gone.com": "?", "a.mixed.com": "?"})
        posts = [h for h, *_ in net.calls]
        self.assertEqual((posts.count("a.up.com"), posts.count("a.blocked.com"), posts.count("a.down.com")), (1, 1, 2))
        self.assertGreaterEqual(clock.t - START, UP.RETRY_AFTER)
        self.assertEqual(out["rates"], [[DAY, round(1 / 3, 4)]])

    def test_an_earlier_server_is_asked_its_own_way_and_its_session_is_ended(self):
        out, _, net, _ = go({"a.old.com": [(500, "text/plain", b"x"), (200, *MCP, {"mcp-session-id": "s1"})]})
        self.assertEqual(last(out, "a.old.com"), "1")
        self.assertIn(b"tools/list", net.calls[0][3])
        self.assertIn(b"initialize", net.calls[1][3])
        self.assertEqual((net.calls[2][1], net.calls[2][2]["Mcp-Session-Id"]), ("DELETE", "s1"))

    def test_no_second_visit_after_the_tool_list_and_waits_are_kept(self):
        tools = {"servers": {key("a.read.com"): {"tried_at": DAY, "tools": []}, key("a.auth.com"): {"tried_at": DAY, "status": "auth"},
                             key("a.unread.com"): {"tried_at": DAY, "status": "unreadable"}, key("a.before.com"): {"tried_at": "2027-01-09", "tools": []}},
                 "hosts": {"a.wait.com": "2027-01-12T00:00:00Z"}}
        up = [(200, *MCP)]
        out, fig, net, _ = go({h: up for h in ("a.read.com", "a.auth.com", "a.unread.com", "a.before.com", "a.wait.com")} |
                              {"a.slow.com": [(429, "", b"", {"retry-after": "172800"})]}, tools=tools)
        self.assertEqual({h for h, *_ in net.calls}, {"a.unread.com", "a.before.com", "a.slow.com"})
        self.assertEqual([last(out, h) for h in ("a.read.com", "a.auth.com", "a.wait.com", "a.slow.com")], ["1", "1", "-", "1"])
        self.assertEqual(out["wait"], {"a.wait.com": "2027-01-12T00:00:00Z", "a.slow.com": "2027-01-12T04:00:00Z"})
        out, _, net, _ = go({"a.slow.com": up}, doc=out, start=START + 86400)  # still asked to wait the next day
        self.assertEqual(net.calls, [])
        self.assertEqual(last(out, "a.slow.com"), "-")

    def test_a_second_run_of_the_day_counts_once(self):
        out, *_ = go({"a.up.com": [(200, *MCP)], "a.down.com": [TimeoutError()]})
        again, _, net, _ = go({"a.up.com": [TimeoutError()], "a.down.com": [(200, *MCP)]}, doc=out, start=START + 3600)
        self.assertEqual(net.calls, [])
        self.assertEqual(again["servers"], out["servers"])

    def test_when_a_day_is_set_aside(self):
        down = {"a.down.com": [TimeoutError()]}
        for refs, aside in [((True, True, True), False), ((False, True, True), False), ((False, True, False), True)]:
            out, fig, *_ = go(down, refs=refs)
            self.assertEqual((fig["set_aside"], last(out, "a.down.com"), len(out["rates"])), (aside, "-" if aside else "0", 0 if aside else 1))
        usual = [[f"2027-01-0{i}", 0.08] for i in range(1, 8)]
        doc = dict(UP.empty(), day="2027-01-09", rates=usual)
        self.assertTrue(go(down, doc=doc, refs=(True, False, True))[1]["set_aside"])
        out, fig, *_ = go(down, doc=doc)  # many failures while our own network works: they count
        self.assertEqual((fig["unusual"], fig["set_aside"], last(out, "a.down.com")), (True, False, "0"))
        self.assertFalse(UP.unusual(0.12, [0.08] * 7))
        self.assertTrue(UP.unusual(0.18, [0.08] * 7))
        self.assertFalse(UP.unusual(0.9, [0.08] * 6))


class Record(unittest.TestCase):
    K = "a" * 16

    def series(self, marks, first=1):
        doc = UP.empty()
        for i, c in enumerate(marks):
            if c != " ":  # a space: no run that day
                doc = UP.check_state(UP.record(doc, UP._back("2027-03-31", len(marks) - 1 - i), {self.K: c} if c != "-" else {}))
        return doc

    def test_calendar_days_not_runs(self):
        self.assertEqual(self.series("11   1")["servers"][self.K], ["2027-03-26", "11---1"])
        doc = self.series("0" * 10 + "1" * 30)
        self.assertEqual(doc["servers"][self.K][1], "1" * 30)
        doc = UP.check_state(UP.record(doc, "2027-05-30", {}))  # a long stop leaves nothing from outside the window
        self.assertEqual(doc["servers"], {})
        with self.assertRaises(UP.BadState):
            UP.record(doc, "2027-05-29", {})

    def test_state_file_and_damage(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "u.json.gz")
            doc = self.series("1?0-1")
            UP.save(p, doc)
            self.assertEqual(UP.load(p), doc)
            with open(p, "wb") as f:
                f.write(b"x")
            self.assertRaises(UP.BadState, UP.load, p)
        for bad in ({self.K: ["2027-03-31", "11"]}, {self.K: ["2027-03-31", "2"]}, {"https://x": ["2027-03-31", "1"]}):
            self.assertRaises(UP.BadState, UP.check_state, dict(UP.empty(), day="2027-03-31", servers=bad))


class Shown(unittest.TestCase):
    ENTRY = entry("a.up.com")

    def shown(self, marks, today="2027-03-31"):
        doc = Record().series(marks)
        doc["servers"] = {key("a.up.com"): v for v in doc["servers"].values()}
        return BI.facts(self.ENTRY, None, None, None, doc, today)

    def card(self, marks, T):
        return BI.card_html(self.shown(marks), T, lambda s: s)

    def test_words(self):
        full = self.card("0" + "1" * 29, Z)
        self.assertIn("近 30 天检测了 30 次，29 次有正常回应。", full)
        self.assertIn("最近一次检测是 2027-03-31，有正常回应。", full)
        self.assertIn("要求先登录或付款也算正常回应", full)
        self.assertIn("Answered normally in 29 of 30 daily checks over the past 30 days.", self.card("0" + "1" * 29, E))
        self.assertIn("从 2027-03-24 开始检测了 7 次，7 次有正常回应。", self.card("11111?11", Z))  # the unclear day is not counted
        few = self.card("111111", Z)
        self.assertNotIn("次有正常回应", few)
        self.assertIn("最近一次检测是 2027-03-31，有正常回应。", few)
        self.assertIn("也可能不接受我们的检测", self.card("0" * 8, Z))
        self.assertNotIn("也可能不接受我们的检测", self.card("0" * 7 + "1", Z))

    def test_nothing_to_say(self):
        self.assertNotIn("uptime", self.shown("???")[0])
        self.assertIn("uptime", self.shown("1", today="2027-04-03")[0])
        self.assertNotIn("uptime", self.shown("1", today="2027-04-04")[0])  # no run for days: nothing old is shown
        self.assertNotIn("uptime", BI.facts(self.ENTRY, None, None)[0])
        self.assertNotIn("检测", BI.card_html(BI.facts(self.ENTRY, None, None), Z, lambda s: s))

    def test_never_part_of_the_score(self):
        import inspect
        self.assertNotIn("uptime", inspect.getsource(S))


if __name__ == "__main__":
    unittest.main()
