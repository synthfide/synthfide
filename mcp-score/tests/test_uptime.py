"""Daily checks of network addresses: what counts as an answer, the 30-day record, days that are set aside, and what
the server page says."""

import errno
import http.client
import os
import socket
import ssl
import re
import sys
import tempfile
import threading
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
MCP = {"jsonrpc": "2.0", "id": 1, "error": {"code": -32600, "message": "no"}}
URL = "https://a.up.com/mcp"
NONE = {"servers": {}, "hosts": {}}


def entry(host, name=None):
    dom = ".".join(host.split(".")[-2:])
    return {
        "server": {
            "name": name or f"{'.'.join(reversed(dom.split('.')))}/{host.split('.')[0]}",
            "version": "1",
            "remotes": [{"type": "streamable-http", "url": f"https://{host}/mcp"}],
        }
    }


def key(host):
    return TL.key_of(f"https://{host}/mcp")


class Net:
    """answers: {host: [answer to each attempt]}; an answer is (status, message[, headers]) or an exception."""

    def __init__(self, answers, end=(200, None, {})):
        self.end = end
        self.answers, self.calls = answers, []

    def __call__(self, url, body, headers, method="POST"):
        host = url.split("/")[2]
        self.calls.append((host, method, headers, body))
        if method == "DELETE":
            return self.end
        n = sum(1 for h, m, *_ in self.calls if h == host and m == "POST") - 1
        a = self.answers[host][min(n, len(self.answers[host]) - 1)]
        if isinstance(a, Exception):
            raise a
        return (*a[:2], a[2] if len(a) > 2 else {})


class Clock:
    def __init__(self, t=START):
        self.t = t

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def go(answers, doc=None, tools=None, refs=(True, True, True), start=START, keep=None, **k):
    net, clock, rounds = Net(answers, **k), Clock(start), iter(refs)
    out, fig = UP.run(
        [entry(h) for h in answers],
        doc or UP.empty(),
        tools or NONE,
        workers=1,
        send=net,
        clock=clock,
        sleep=clock.sleep,
        references=lambda: next(rounds),
        keep=keep,
    )
    UP.check_state(out)
    return out, fig, net, clock


def last(doc, host):
    return (doc["servers"].get(key(host)) or [None, "-"])[1][-1]


class Answers(unittest.TestCase):
    def test_what_counts(self):
        for status, msg, want in [
            (200, MCP, "1"),
            (400, MCP, "1"),
            (404, MCP, "1"),
            (200, {"jsonrpc": "2.0", "id": 1, "result": {}}, "1"),
            (401, None, "1"),
            (402, None, "1"),
            (429, None, "1"),
            (403, None, "?"),
            (404, None, "?"),
            (302, None, "?"),
            (200, None, "?"),
            (200, {}, "?"),
            (200, {"message": "jsonrpc"}, "?"),
            (200, {"jsonrpc": "2.0"}, "?"),
            (200, [MCP], "?"),
            (200, {"jsonrpc": "2.0", "result": {}}, "?"),
            (200, {"jsonrpc": "2.0", "id": 999, "result": {}}, "?"),
            (400, {"jsonrpc": "2.0", "id": 1, "error": {}}, "?"),
            (200, dict(MCP, result={}), "?"),
            (400, dict(MCP, id="server-error"), "1"),
            (500, MCP, "0"),
            (503, None, "0"),
            (410, MCP, "0"),
        ]:
            self.assertEqual(UP.judge(status, msg), want, (status, msg))

    def test_trouble_on_our_side_is_never_a_failure_of_theirs(self):
        for ex, want in [
            (socket.gaierror(socket.EAI_NONAME, "x"), "0"),
            (socket.gaierror(socket.EAI_AGAIN, "x"), "?"),
            (TimeoutError(), "0"),
            (OSError("name lookups busy"), "?"),
            (OSError("name lookup out of time"), "?"),
            (TL.NonPublicAddress("x"), "?"),
            (OSError(errno.ENETUNREACH, "x"), "?"),
            (OSError(errno.EMFILE, "x"), "?"),
            (OSError(errno.ENOBUFS, "x"), "?"),
            (OSError(errno.EADDRNOTAVAIL, "x"), "?"),
            (MemoryError(), "?"),
            (RuntimeError("can't start new thread"), "?"),
            (OSError(errno.EHOSTUNREACH, "x"), "0"),
            (ssl.SSLCertVerificationError(1, "x"), "0"),
            (ConnectionRefusedError(), "0"),
            (http.client.RemoteDisconnected("x"), "0"),
        ]:
            self.assertEqual(UP.failed(ex), want, ex)

    def test_one_exchange(self):
        """ask() against a small local server: what it hands to judge(), and a slow answer cut off in time."""
        import threading
        import time
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from socketserver import ThreadingMixIn

        m = b'{"jsonrpc":"2.0","id":1,"result":{}}'
        pages = {
            "/json": ("application/json", m),
            "/sse": ("text/event-stream", b"data: " + m + b"\n\n"),
            "/silent": ("text/event-stream", b""),
            "/blank": ("application/json", b"{" + b" " * 70000),
            "/page": ("text/html", b"<html>"),
        }

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                if self.path == "/slow":
                    time.sleep(1.5)
                kind, body = pages.get(self.path, pages["/json"])
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        class Server(ThreadingMixIn, HTTPServer):
            daemon_threads = True

            def handle_error(self, *a):
                pass

        class Plain(TL._Cut, http.client.HTTPConnection):
            def connect(self):
                super().connect()
                self.track(self.sock)

        def queue_full(host):
            class Busy(Plain):
                def connect(self):
                    time.sleep(0.7)
                    raise OSError("name lookups busy")

            return Busy("127.0.0.1", 1)

        self.assertEqual(
            UP.probe(URL, send=lambda u, b, h, method="POST": UP.ask(u, b, h, method, timeout=0.6, connect=queue_full))[
                0
            ],
            "?",
        )
        srv = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            for path, want in [
                ("/json", "1"),
                ("/sse", "1"),
                ("/silent", "?"),
                ("/blank", "?"),
                ("/page", "?"),
                ("/slow", "0"),
            ]:
                send = lambda u, b, h, method="POST": UP.ask(
                    u, b, h, method, timeout=0.6, connect=lambda _: Plain("127.0.0.1", srv.server_port)
                )  # noqa: E731
                self.assertEqual(UP.probe("https://a.up.com" + path, send=send)[0], want, path)
        finally:
            srv.shutdown()
            srv.server_close()


class Run(unittest.TestCase):
    def test_a_failure_needs_two_attempts_ten_minutes_apart(self):
        down, page = TimeoutError(), (404, None)
        out, fig, net, clock = go(
            {
                "a.up.com": [(200, MCP)],
                "a.back.com": [down, (200, MCP)],
                "a.down.com": [down],
                "a.blocked.com": [(403, None)],
                "a.gone.com": [page],
                "a.mixed.com": [down, page],
            }
        )
        self.assertEqual(
            {h: last(out, h) for h in net.answers},
            {
                "a.up.com": "1",
                "a.back.com": "1",
                "a.down.com": "0",
                "a.blocked.com": "?",
                "a.gone.com": "?",
                "a.mixed.com": "?",
            },
        )
        posts = [h for h, *_ in net.calls]
        self.assertEqual((posts.count("a.up.com"), posts.count("a.blocked.com"), posts.count("a.down.com")), (1, 1, 2))
        self.assertGreaterEqual(clock.t - START, UP.RETRY_AFTER)
        self.assertEqual(out["rates"], [[DAY, round(1 / 3, 4)]])

    def test_an_earlier_server_is_asked_its_own_way_and_its_session_is_ended(self):
        out, _, net, _ = go({"a.old.com": [(500, None), (200, MCP, {"mcp-session-id": "s1"})]})
        self.assertEqual(last(out, "a.old.com"), "1")
        self.assertIn(b"tools/list", net.calls[0][3])
        self.assertIn(b"initialize", net.calls[1][3])
        self.assertEqual((net.calls[2][1], net.calls[2][2]["Mcp-Session-Id"]), ("DELETE", "s1"))

    def test_no_second_visit_after_the_tool_list_and_waits_are_kept(self):
        tools = {
            "servers": {
                key("a.read.com"): {"tried_at": DAY, "tools": []},
                key("a.auth.com"): {"tried_at": DAY, "status": "auth"},
                key("a.unread.com"): {"tried_at": DAY, "status": "unreadable"},
                key("a.before.com"): {"tried_at": "2027-01-09", "tools": []},
            },
            "hosts": {"a.wait.com": "2027-01-12T00:00:00Z"},
        }
        up = [(200, MCP)]
        out, fig, net, _ = go(
            {h: up for h in ("a.read.com", "a.auth.com", "a.unread.com", "a.before.com", "a.wait.com")}
            | {"a.slow.com": [(429, None, {"retry-after": "172800"})]},
            tools=tools,
        )
        self.assertEqual({h for h, *_ in net.calls}, {"a.unread.com", "a.before.com", "a.slow.com"})
        self.assertEqual(
            [last(out, h) for h in ("a.read.com", "a.auth.com", "a.wait.com", "a.slow.com")], ["1", "1", "-", "1"]
        )
        self.assertEqual(out["wait"], {"a.wait.com": "2027-01-12T00:00:00Z", "a.slow.com": "2027-01-12T04:00:00Z"})
        out, _, net, _ = go({"a.slow.com": up}, doc=out, start=START + 86400)  # still asked to wait the next day
        self.assertEqual(net.calls, [])
        self.assertEqual(last(out, "a.slow.com"), "-")

    def test_a_second_run_of_the_day_asks_nobody_twice(self):
        hosts = {
            "a.up.com": [(200, MCP)],
            "a.down.com": [TimeoutError()],
            "a.no.com": [(403, None)],
            "a.page.com": [(200, None)],
        }
        for refs in ((True, True, True), (False, False, False)):
            out, *_ = go(hosts, refs=refs)
            again, _, net, _ = go({h: [(200, MCP)] for h in hosts}, doc=out, start=START + 3600)
            self.assertEqual(net.calls, [])
            self.assertEqual(
                (again["servers"], again["rates"][:1]), (out["servers"], out["rates"] or again["rates"][:1])
            )
        out, fig, net, clock = go(hosts)  # the run ends before the second attempt: asked, not counted, not asked again
        cut, *_ = UP.run(
            [entry("a.down.com")],
            UP.empty(),
            NONE,
            budget_s=60,
            workers=1,
            send=Net(hosts),
            clock=(c := Clock()),
            sleep=c.sleep,
            references=lambda: True,
        )
        self.assertEqual(last(cut, "a.down.com"), "?")
        tools = dict(NONE, servers={key("a.up.com"): {"tried_at": DAY, "tools": []}})
        self.assertEqual(
            go({"a.up.com": [(200, MCP)]}, doc=out, tools=tools)[0]["rates"], out["rates"]
        )  # the day's rate, not the rerun's

    def test_a_run_that_is_cut_off_leaves_nobody_asked_twice(self):
        hosts, kept = {"a.down.com": [TimeoutError()], "a.up.com": [(200, MCP)]}, []

        def cut(at):
            def keep(doc):
                kept.append(UP.check_state(doc))
                return len(kept) % 3 != at

            return keep

        for at, asked in (
            (1, 0),
            (2, 2),
        ):  # it stops when a state cannot be kept: before anyone is asked, or before the second attempts
            kept.clear()
            net, clock = Net(hosts), Clock()
            with self.assertRaises(UP.BadState):
                UP.run(
                    [entry(h) for h in hosts],
                    UP.empty(),
                    NONE,
                    workers=1,
                    send=net,
                    clock=clock,
                    sleep=clock.sleep,
                    references=lambda: True,
                    keep=cut(at),
                )
            self.assertEqual(len(net.calls), asked)
            self.assertEqual([last(kept[-1], h) for h in hosts], ["?", "?"])
            again, _, net, _ = go(hosts, doc=kept[-1], start=START + 3600)
            self.assertEqual(net.calls, [])
            with tempfile.TemporaryDirectory() as d:  # nor by the tool lists: a request to wait may have gone unseen
                got = TL.begin(
                    [entry("a.down.com")],
                    os.path.join(d, "t.json.gz"),
                    "r",
                    first=True,
                    clock=lambda: START + 3600,
                    waits=kept[-1]["wait"],
                )
                self.assertEqual(got["due"], 0)
        self.assertEqual(go(hosts, keep=lambda doc: True)[0]["wait"], {})  # a run that ends keeps only real waits

    def test_an_attempt_that_never_ends_holds_up_nobody_else(self):
        hosts, never = ["a.up.com", "b.hang.com", "c.down.com"], threading.Event()
        self.addCleanup(never.set)
        for hangs_at in (1, 2):  # in the first attempt, then in the second
            with self.subTest(attempt=hangs_at):
                clock, calls = Clock(), []

                def send(url, body, headers, method="POST"):
                    host = url.split("/")[2]
                    calls.append(host)
                    if host == "b.hang.com" and calls.count(host) == hangs_at:
                        clock.sleep(UP.STUCK + 1)
                        never.wait()
                    if host == "a.up.com":
                        return 200, MCP, {}
                    raise TimeoutError

                got, kept = [], []
                t = threading.Thread(
                    target=lambda: got.append(
                        UP.run(
                            [entry(h) for h in hosts],
                            UP.record(UP.empty(), "2027-01-09", {key("b.hang.com"): "1"}),
                            NONE,
                            workers=2,
                            send=send,
                            clock=clock,
                            sleep=clock.sleep,
                            references=lambda: True,
                            keep=lambda doc: kept.append(doc) or True,
                        )
                    ),
                    daemon=True,
                )
                t.start()
                t.join(20)
                self.assertTrue(got, "the run never ended")
                out, fig = got[0]
                self.assertEqual([last(out, h) for h in hosts], ["1", "?", "0"])
                self.assertEqual([last(d, "b.hang.com") for d in kept], ["?", "?"])  # asked, should the run be cut off
                self.assertEqual(fig["never_ended"], 1)
                self.assertEqual(list(out["wait"]), ["b.hang.com"])  # it may have asked us to wait, unseen
                self.assertEqual(calls.count("b.hang.com"), hangs_at)
                # unknown is neither a failure nor yesterday's answer under today's date
                f = UP.fact({"type": "streamable-http", "url": "https://b.hang.com/mcp"}, out, "com.hang/b", DAY)
                self.assertEqual((f["checked"], f["last_checked"]), (1, "2027-01-09"))

    def test_an_answer_that_comes_too_late_is_unknown_even_while_others_are_asked(self):
        clock, calls = Clock(), []

        def send(url, body, headers, method="POST"):
            host = url.split("/")[2]
            calls.append(host)
            if host == "a.slow.com" and calls.count(host) == 2:
                clock.sleep(UP.STUCK + 10)  # it does end, far too late, before the run has gone on without it
            raise TimeoutError

        out, fig = UP.run(
            [entry(h) for h in ("a.slow.com", "b.down.com")],
            UP.empty(),
            NONE,
            workers=1,
            send=send,
            clock=clock,
            sleep=clock.sleep,
            references=lambda: True,
        )
        self.assertEqual([last(out, h) for h in ("a.slow.com", "b.down.com")], ["?", "0"])
        self.assertEqual((fig["never_ended"], list(out["wait"])), (1, ["a.slow.com"]))

    def test_a_reference_check_that_never_ends_counts_as_trouble_of_ours(self):
        never = threading.Event()
        self.addCleanup(never.set)
        self.assertFalse(UP.within(0.05, never.wait))
        self.assertTrue(UP.within(5, lambda: True))

    def test_an_optional_job_stops_its_long_step_before_its_own_limit(self):
        """GitHub ends the whole run as cancelled when a job reaches its limit, continue-on-error or not, and the site
        is published only after a run that succeeded."""
        path = os.path.join(os.path.dirname(__file__), "../../.github/workflows/mcp-score.yml")
        with open(path, encoding="utf-8") as f:
            jobs = re.split(r"(?m)^  (?=[a-z]+:\n)", f.read().split("\njobs:\n")[1])
        optional = [j for j in jobs if re.search(r"(?m)^    continue-on-error: true", j)]
        self.assertEqual({j.split(":")[0] for j in optional}, {"tools", "uptime", "agents", "osv"})
        for j in optional:
            limit = int(re.search(r"(?m)^    timeout-minutes: (\d+)", j)[1])
            steps = [int(n) for n in re.findall(r"(?m)^        timeout-minutes: (\d+)", j)]
            self.assertTrue(steps and sum(steps) <= limit - 5, j.split(":")[0])
            if j.startswith("uptime:"):  # no step without a limit: a slow start cannot use up the time of the rest
                self.assertEqual(len(steps), len(re.findall(r"(?m)^      - ", j)))

    def test_held_hosts_are_left_alone(self):
        up = [(200, MCP)]
        for tools in (
            dict(NONE, held={"a.held.com": "2027-01-01T00:00:00Z"}),
            dict(NONE, open={"hosts": ["a.held.com"]}),
        ):
            out, _, net, _ = go({"a.held.com": up, "a.up.com": up}, tools=tools)
            self.assertEqual(({h for h, *_ in net.calls}, last(out, "a.held.com")), ({"a.up.com"}, "-"))

    def test_a_request_to_wait_when_a_session_ends_is_kept(self):
        out, *_ = go({"a.up.com": [(200, MCP, {"mcp-session-id": "s"})]}, end=(429, None, {"retry-after": "172800"}))
        self.assertEqual((last(out, "a.up.com"), out["wait"]), ("1", {"a.up.com": "2027-01-12T04:00:00Z"}))
        with tempfile.TemporaryDirectory() as d:  # and the reading of tool lists keeps to it
            w, st = os.path.join(d, "u.json.gz"), os.path.join(d, "t.json.gz")
            UP.save(w, out)
            waits = TL._waits(w)
            self.assertEqual(waits, out["wait"])
            for t, due in ((START + 86400, 0), (START + 3 * 86400, 1)):
                got = TL.begin([entry("a.up.com")], st, "r", first=True, clock=lambda: t, waits=waits)
                self.assertEqual(got["due"], due)
            with open(w, "wb") as f:
                f.write(b"x")
            self.assertRaises(TL.BadState, TL._waits, w)
            self.assertEqual(TL._waits(os.path.join(d, "none")), {})

    def test_a_domain_gets_its_requests_once_a_day(self):
        many = {f"h{i:03}.big.com": [TimeoutError()] for i in range(200)}
        reg = {h: [(200, MCP, {"mcp-session-id": "s"})] for h in many}
        out, fig, net, _ = go(reg)
        self.assertLessEqual(len(net.calls), TL.DOMAIN_REQUESTS)
        self.assertEqual(fig["not_asked"], 200 - TL.DOMAIN_REQUESTS // UP.COST)
        _, _, net, _ = go(reg, doc=out, start=START + 3600)
        self.assertEqual(net.calls, [])
        _, _, net, _ = go(reg, doc=out, start=START + 86400)  # the next day begins with those left out
        moved = {h.replace("h", "x"): a for h, a in reg.items()}  # other addresses of the domain, later the same day
        self.assertEqual(go(moved, doc=out, start=START + 7200)[2].calls, [])
        _, _, net, _ = go(reg, doc=out, start=START + 86400)
        self.assertEqual({h for h, *_ in net.calls[:100]} & {h for h in reg if last(out, h) != "-"}, set())

    def test_when_a_day_is_set_aside(self):
        down = {"a.down.com": [TimeoutError()]}
        for refs, aside in [((True, True, True), False), ((False, True, True), False), ((False, True, False), True)]:
            out, fig, *_ = go(down, refs=refs)
            self.assertEqual(
                (fig["set_aside"], last(out, "a.down.com"), len(out["rates"])),
                (aside, "?" if aside else "0", 0 if aside else 1),
            )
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
                doc = UP.check_state(
                    UP.record(doc, UP._back("2027-03-31", len(marks) - 1 - i), {self.K: c} if c != "-" else {})
                )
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
        self.assertIn(
            "从 2027-03-24 开始检测了 7 次，7 次有正常回应。", self.card("11111?11", Z)
        )  # the unclear day is not counted
        few = self.card("111111", Z)
        self.assertNotIn("次有正常回应", few)
        self.assertIn("最近一次检测是 2027-03-31，有正常回应。", few)
        self.assertIn("也可能不接受我们的检测", self.card("0" * 8, Z))
        self.assertNotIn("也可能不接受我们的检测", self.card("0" * 7 + "1", Z))

    def test_nothing_to_say(self):
        self.assertNotIn("uptime", self.shown("???")[0])
        self.assertIn("uptime", self.shown("1", today="2027-04-03")[0])
        u = self.shown("0" + "1" * 29, today="2027-04-01")[0][
            "uptime"
        ]  # the window ends today, whenever the last run was
        self.assertEqual((u["checked"], u["answered"], u["since"], u["full_window"]), (29, 29, "2027-03-03", True))
        self.assertNotIn("uptime", self.shown("1", today="2027-04-04")[0])  # no run for days: nothing old is shown
        self.assertNotIn("uptime", BI.facts(self.ENTRY, None, None)[0])
        self.assertNotIn("检测", BI.card_html(BI.facts(self.ENTRY, None, None), Z, lambda s: s))

    def test_never_part_of_the_score(self):
        import inspect

        self.assertNotIn("uptime", inspect.getsource(S))


if __name__ == "__main__":
    unittest.main()
