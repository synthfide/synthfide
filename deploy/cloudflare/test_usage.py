import unittest

import usage


def u(total, projected, level=None):
    return {"date": "2026-12-17", "until": "12:00 UTC", "total": total, "projected": projected,
            "percent": round(100 * total / usage.LIMIT, 1), "level": usage.level(total) if level is None else level,
            "workers": {}}


class Usage(unittest.TestCase):
    def test_levels(self):
        self.assertEqual([usage.level(n) for n in (0, 49_999, 50_000, 79_999, 80_000, 150_000)], [0, 0, 50, 50, 80, 80])

    def test_alert_at_50_and_80_percent_once_a_day_each(self):
        self.assertIsNone(usage.alert_title(u(10_000, 30_000)))
        self.assertIn("at 50% of", usage.alert_title(u(50_000, 90_000)))
        self.assertIn("at 80% of", usage.alert_title(u(85_000, 120_000)))
        self.assertIn("(2026-12-17)", usage.alert_title(u(85_000, 120_000)))

    def test_alert_on_a_pace_that_passes_the_limit_before_50_percent(self):
        self.assertIn("pace", usage.alert_title(u(30_000, 140_000)))
        self.assertIsNone(usage.alert_title(u(5_000, 120_000)))  # too early in the day to tell

    def test_reads_every_allowance_and_adds_the_rows_up(self):
        asked = []

        def get(query, variables):
            table = next(a[1] for a in usage.ALLOWANCES.values() if a[1] + "(" in query)
            asked.append(table)
            self.assertEqual(variables, {"day": "2026-12-27"})
            fields = {a[2] for a in usage.ALLOWANCES.values() if a[1] == table}
            return {table: [{"sum": dict.fromkeys(fields, 2)}, {"sum": dict.fromkeys(fields, 3)}]}
        self.assertEqual(usage.allowances("2026-12-27", get), dict.fromkeys(usage.ALLOWANCES, 5))
        self.assertEqual(len(asked), len(set(asked)))
        self.assertEqual(usage.allowances("2026-12-27", lambda q, v: {t: [] for t in asked}), dict.fromkeys(usage.ALLOWANCES, 0))

    def test_one_email_for_each_allowance_and_level(self):
        none = dict.fromkeys(usage.ALLOWANCES, 0)
        sent = []
        for used in (none, {**none, "object_duration": 6_499}, {**none, "object_duration": 6_500},
                     {**none, "object_duration": 10_400, "database_rows_written": 50_000}):
            usage.mail("2026-12-27", used, lambda subject, text, key: sent.append((key, subject, text)))
        self.assertEqual([k for k, _, _ in sent], ["usage-2026-12-27-object_duration-50", "usage-2026-12-27-object_duration-80",
                                                   "usage-2026-12-27-database_rows_written-50"])
        self.assertIn("80%", sent[1][1])
        self.assertIn("10,400", sent[1][2])
        self.assertIn("13,000", sent[1][2])


if __name__ == "__main__":
    unittest.main()
