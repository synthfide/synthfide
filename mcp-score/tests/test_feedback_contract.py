"""Rules the feedback code relies on across TypeScript, Python and the site's JS.

Each test pins one rule that was only implied before, or one bug that was fixed.
"""
import pathlib, re, unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
TS = (ROOT / "mcp-server/src/feedback.ts").read_text(encoding="utf-8")
JS = (ROOT / "mcp-score/static/mcp.js").read_text(encoding="utf-8")
PY = (ROOT / "mcp-score/feedback_daily.py").read_text(encoding="utf-8")
DATA = (ROOT / "mcp-server/src/data.ts").read_text(encoding="utf-8")


def ts_list(name):
    m = re.search(r"export const %s = \[([^\]]*)\]" % name, TS)
    return re.findall(r'"([a-z_]+)"', m.group(1))


class Contract(unittest.TestCase):
    def test_states_match_between_worker_and_daily_job(self):
        py = re.findall(r'"([a-z_]+)"', re.search(r"^STATES = \(([^)]*)\)", PY, re.M).group(1))
        self.assertEqual(py, ts_list("STATES"))

    def test_site_done_states_are_real_states_except_received(self):
        done = re.findall(r"([a-z_]+):1", re.search(r"var DONE=\{([^}]*)\}", JS).group(1))
        self.assertEqual(sorted(done), sorted(s for s in ts_list("STATES") if s != "received"))

    def test_site_reasons_are_accepted_by_worker(self):
        block = re.search(r"var REASONS=\{(.*?)\};", JS, re.S).group(1)
        ids = set(re.findall(r'\["([a-z_]+)",', block))
        self.assertTrue(ids)
        self.assertLessEqual(ids, set(ts_list("REASONS")))

    def test_site_kinds_and_votes_are_accepted_by_worker(self):
        kinds = set(re.findall(r'kind:"([a-z_]+)"', JS))
        self.assertTrue(kinds)
        self.assertLessEqual(kinds, set(ts_list("KINDS")))
        votes = set(re.findall(r'data-vote="([a-z_]+)"', JS))
        self.assertEqual(votes, set(ts_list("VOTES")))

    def test_every_scored_check_can_be_reported(self):
        labels = set(re.findall(r'^  ([a-z_]+): \[', DATA, re.M))
        score = (ROOT / "mcp-score/score.py").read_text(encoding="utf-8")
        checks = set(re.findall(r'^    \("([a-z_]+)", "[a-z]+", \d+,', score, re.M))
        self.assertGreater(len(checks), 5)
        self.assertEqual(checks - labels, set())

    def test_every_feedback_label_is_bilingual(self):
        part = JS[JS.index("var REASONS"):]
        for en, zh in re.findall(r'T\("([^"]*)","([^"]*)"\)', part):
            self.assertTrue(en and zh, (en, zh))
            self.assertRegex(zh, r"[\u4e00-\u9fff]", en)

    def test_feedback_chips_do_not_reuse_site_chip_class(self):
        # bug: ".chip" is absolutely positioned in site.css, so reason buttons stacked on top of each other
        part = JS[JS.index("var REASONS"):]
        self.assertNotIn('class="chip"', part)
        self.assertIn("fbchip", part)

    def test_scores_never_read_feedback(self):
        # feedback must never change a score: only the daily job and the worker touch it
        for p in list((ROOT / "mcp-score").glob("*.py")) + [ROOT / "mcp-server/src/data.ts"]:
            if p.name not in ("feedback_daily.py", "build.py"):  # build.py only draws the footer link
                self.assertNotIn("feedback", p.read_text(encoding="utf-8").lower(), p.name)

    def test_public_summary_has_counts_only(self):
        body = re.search(r"def public_summary\(.*?\n(?=def |\Z)", PY, re.S).group(0)
        self.assertNotIn("message", body)

    def test_enter_does_not_send_during_ime_composition(self):
        # bug class: Chinese input methods confirm a word with Enter
        self.assertIn("isComposing", JS)
        self.assertIn("229", JS)


if __name__ == "__main__":
    unittest.main()
