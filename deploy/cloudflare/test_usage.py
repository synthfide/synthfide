import io
import unittest
import urllib.error
from unittest import mock

import usage

DAY = ("2026-12-27T00:00:00Z", "2026-12-27T12:00:00Z")
NONE = dict.fromkeys(usage.ALLOWANCES, 0)


def answer(query, values, bad=()):
    table = next(a[1] for a in usage.ALLOWANCES.values() if a[1] + "(" in query)
    if table in bad:
        raise RuntimeError("no")
    fields = {a[2] for a in usage.ALLOWANCES.values() if a[1] == table}
    return {table: [{"sum": dict.fromkeys(fields, 2)}, {"sum": dict.fromkeys(fields, 3)}]}


class Usage(unittest.TestCase):
    def test_reads_every_allowance_and_adds_the_rows_up(self):
        self.assertEqual(usage.allowances(*DAY, answer), (dict.fromkeys(usage.ALLOWANCES, 5), []))

    def test_one_that_cannot_be_read_is_reported_and_holds_up_no_other(self):
        used, failed = usage.allowances(*DAY, lambda q, v: answer(q, v, ["d1AnalyticsAdaptiveGroups"]))
        self.assertEqual(set(usage.ALLOWANCES) - set(used), {"database_rows_read", "database_rows_written"})
        self.assertEqual(len(failed), 1)
        sent = []
        used["object_requests"] = 90_000
        usage.mail("2026-12-27", used, send=lambda *m: sent.append(m))
        self.assertEqual(len(sent), 1)

    def test_levels(self):
        for n, want in ((49_999, []), (50_000, [50]), (79_999, [50]), (80_000, [80]), (150_000, [80])):
            self.assertEqual([lv for _, lv in usage.reached({"object_requests": n})], want)

    def test_warns_before_half_when_the_pace_would_pass_the_limit(self):
        self.assertEqual(usage.reached({"object_requests": 30_000}, 0.25), [("object_requests", 0)])
        self.assertEqual(usage.reached({"object_requests": 30_000}, 0.5), [])
        self.assertEqual(usage.reached({"object_requests": 5_000}, 1 / 24), [])  # too early in the day to tell

    def test_one_email_for_each_allowance_and_level(self):
        sent = []
        for used in (
            NONE,
            {**NONE, "object_duration": 6_500},
            {**NONE, "object_duration": 10_400, "database_rows_written": 50_000},
        ):
            self.assertEqual(
                usage.mail("2026-12-27", used, send=lambda subject, text, key: sent.append((key, subject, text))), []
            )
        self.assertEqual(
            [k for k, _, _ in sent],
            [
                "usage-2026-12-27-object_duration-50",
                "usage-2026-12-27-object_duration-80",
                "usage-2026-12-27-database_rows_written-50",
            ],
        )
        self.assertIn("80%", sent[1][1])
        self.assertIn("10,400", sent[1][2])
        self.assertIn("13,000", sent[1][2])

    def test_an_email_that_fails_holds_up_no_other_and_is_reported(self):
        send = mock.Mock(side_effect=[RuntimeError("HTTP 500"), None])
        self.assertEqual(
            usage.mail("2026-12-27", {**NONE, "object_duration": 13_000, "object_requests": 60_000}, send=send),
            ["HTTP 500"],
        )
        self.assertEqual(send.call_count, 2)

    def test_sent_before_is_done_and_still_being_sent_is_tried_again(self):
        def refused(name):
            return urllib.error.HTTPError("", 409, "", {}, io.BytesIO(name.encode()))

        with (
            mock.patch.dict("os.environ", RESEND_API_KEY="k"),
            mock.patch("time.sleep"),
            mock.patch("urllib.request.urlopen") as send,
        ):
            send.side_effect = [refused("invalid_idempotent_request")]
            usage.post("a", "b", "c")
            send.side_effect = [refused("concurrent_idempotent_requests") for _ in range(3)]
            self.assertRaises(RuntimeError, usage.post, "a", "b", "c")
            self.assertEqual(send.call_count, 4)


if __name__ == "__main__":
    unittest.main()
