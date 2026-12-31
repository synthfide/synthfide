"""Exercise both workflow writers against a local bare remote."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


HERE = Path(__file__).resolve().parents[1]
LOG = "archive/mirrors.jsonl"


class LedgerPush(unittest.TestCase):
    def git(self, cwd, *args):
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.scan, self.mirror = self.root / "scan", self.root / "mirror"
        self.remote = self.root / "remote.git"
        self.git(self.root, "init", "--bare", "-b", "mcp-data", "remote.git")
        self.git(self.root, "clone", "remote.git", "scan")
        self.git(self.scan, "config", "user.name", "Test")
        self.git(self.scan, "config", "user.email", "test@example.org")
        self.git(self.scan, "config", "core.autocrlf", "false")
        (self.scan / "archive").mkdir()
        self.record("archive/chain.jsonl", b"first\n")
        self.git(self.scan, "push", "origin", "HEAD:mcp-data")
        self.git(self.root, "clone", "-c", "core.autocrlf=false", "--depth=1", "--no-local", "remote.git", "mirror")
        (self.root / "push.sh").write_bytes((HERE / "push_ledger.sh").read_bytes().replace(b"\r\n", b"\n"))
        (self.root / "rows").write_bytes(b'{"date":"2026-12-18"}\n')

    def record(self, name, contents):
        (self.scan / name).write_bytes(contents)
        self.git(self.scan, "add", name)
        self.git(self.scan, "commit", "-qm", name)
        return self.git(self.scan, "rev-parse", "HEAD")

    def push(self, cwd, before="", success=True):
        # Interleave another writer between fetch and push, without timing dependencies.
        body = before + "\nsource ../push.sh" + (" ../rows" if cwd == self.mirror else "")
        result = subprocess.run(
            [shutil.which("bash") or "bash", "-ec", body], cwd=cwd, capture_output=True, text=True, timeout=45
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stderr

    def test_scan_after_mirror_keeps_the_exact_history_revision(self):
        workflow = (HERE.parent / ".github/workflows/mcp-score.yml").read_text(encoding="utf-8")
        self.assertNotIn("git push -q origin", workflow)
        for step in ("Update the claim ledger", "Publish history and archive together"):
            self.assertIn("bash ../mcp-score/push_ledger.sh", workflow.split(step)[1].split("      - name:")[0])
        revision = self.record("history.txt", b"signed history")
        self.record("archive/chain.jsonl", revision.encode())
        self.push(self.mirror)
        self.push(self.scan)
        self.assertEqual(self.git(self.remote, "show", "HEAD:archive/chain.jsonl"), revision)
        self.git(self.remote, "merge-base", "--is-ancestor", revision, "HEAD")
        self.assertEqual(self.git(self.remote, "show", "HEAD:" + LOG), '{"date":"2026-12-18"}')

    def test_mirror_refetches_after_push_conflict_and_appends_only_missing_rows(self):
        self.record(LOG, b'{"date":"2026-12-17"}\n')
        self.record("archive/chain.jsonl", b"second\n")
        self.push(
            self.mirror,
            """
git() {
  if [[ $1 == push && ! -e ../raced ]]; then
    touch ../raced
    command git -C ../scan push -q origin HEAD:mcp-data || exit 1
  fi
  command git "$@"
}
""",
        )
        self.push(self.mirror)
        self.assertEqual(self.git(self.remote, "show", "HEAD:archive/chain.jsonl"), "second")
        self.assertEqual(
            self.git(self.remote, "show", "HEAD:" + LOG).splitlines(),
            ['{"date":"2026-12-17"}', '{"date":"2026-12-18"}'],
        )

    def test_mirror_retries_are_bounded_and_unrelated_scan_conflicts_stop_publication(self):
        self.push(
            self.mirror,
            """
git() {
  if [[ $1 == push ]]; then echo attempt >> ../tries; return 1; fi
  command git "$@"
}
""",
            success=False,
        )
        self.assertEqual((self.root / "tries").read_text().splitlines(), ["attempt"] * 4)
        initial = self.git(self.scan, "rev-parse", "HEAD")
        self.record("claims.json", b"changed")
        self.git(self.scan, "push", "origin", "HEAD:mcp-data")
        self.git(self.scan, "switch", "--detach", initial)
        self.record("history.txt", b"outdated")
        self.push(self.scan, success=False)
        self.assertEqual(self.git(self.remote, "show", "HEAD:claims.json"), "changed")
