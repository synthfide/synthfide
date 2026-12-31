"""Exercise the workflow counters without a network connection."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
METRICS = ROOT / "mcp-score/metrics"


class Metrics(unittest.TestCase):
    def test_headers_only_and_no_request_contents_in_report(self):
        program = """
import sys
from concurrent.futures import ThreadPoolExecutor
def send(i):
    sys.audit("http.client.send", None, b"POST /private HTTP/1.1\\r\\n\\r\\n")
    sys.audit("http.client.send", None, b'{"message":"private"}')
    sys.audit("http.client.send", None, b"POST body text")
with ThreadPoolExecutor(4) as pool:
    list(pool.map(send, range(35)))
"""
        with tempfile.TemporaryDirectory() as tmp:
            counter = Path(tmp, "counter")
            env = dict(os.environ, PYTHONPATH=str(METRICS), SCORE_REQUESTS=str(counter))
            subprocess.run([sys.executable, "-c", program], env=env, check=True)
            self.assertEqual(counter.read_text().strip(), "35")

    @unittest.skipUnless(shutil.which("bash"), "requires bash")
    def test_time_and_count_in_log_and_summary_even_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp, "summary")
            env = dict(
                os.environ,
                BASH_ENV=(METRICS / "step.sh").as_posix(),
                RUNNER_TEMP=Path(tmp).as_posix(),
                GITHUB_ACTION="fetch_registry",
                GITHUB_JOB="registry",
                GITHUB_WORKSPACE=ROOT.as_posix(),
                GITHUB_STEP_SUMMARY=summary.as_posix(),
            )
            result = subprocess.run(
                [
                    shutil.which("bash"),
                    "-ec",
                    'printf "1\\n2\\n" > "$SCORE_REQUESTS"; curl --version >/dev/null; exit 9',
                ],
                env=env,
                capture_output=True,
            )
            self.assertEqual(result.returncode, 9, result.stderr)
            self.assertIn(result.stdout, summary.read_bytes())
            self.assertIn("未计入其他程序", summary.read_text(encoding="utf-8"))
            self.assertRegex(
                result.stdout.decode(),
                r"registry / fetch_registry .*\d+\.\d+s .*Python request headers .* 3 .*curl calls .* 1",
            )
