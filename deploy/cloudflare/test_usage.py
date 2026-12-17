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


if __name__ == "__main__":
    unittest.main()
