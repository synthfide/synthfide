import shutil
import os, pathlib, re, subprocess, tempfile, unittest
from datetime import datetime, timedelta, timezone

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "space.sh"


class Space(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = pathlib.Path(t.name)

    def sh(self, *args, script=SCRIPT):
        r = subprocess.run(
            [
                shutil.which("bash"),
                "-c",
                'export PATH="$(cd "$1" && pwd):$PATH"; shift; exec bash "$@"',
                "test",
                self.dir.as_posix(),
                script.as_posix(),
                *args,
            ],
            capture_output=True,
            text=True,
        )
        return r.returncode, r.stdout

    def key(self, status, days=None):
        ends = (
            ""
            if days is None
            else f"github-authentication-token-expiration: {datetime.now(timezone.utc) + timedelta(days=days, hours=1):%Y-%m-%d %H:%M:%S} UTC\r\n"
        )
        curl = self.dir / "curl"
        curl.write_text(f"#!/bin/sh\ncat <<'X'\nHTTP/2 {status}\r\n{ends}\r\nstatus:{status}\nX\n", newline="\n")
        curl.chmod(0o755)
        return self.sh("key")

    def test_the_key_is_named_a_month_before_it_ends_and_when_it_no_longer_works(self):
        self.assertEqual(self.key(200, 200)[0], 0)
        self.assertEqual(self.key(200)[0], 0)
        self.assertEqual(self.key(200, 31)[0], 0)
        code, said = self.key(200, 30)
        self.assertEqual(code, 3)
        self.assertIn("ends in 30 days", said)
        self.assertIn("deploy/space-key.md", said)
        for status in (401, 403, 404):
            code, said = self.key(status)
            self.assertEqual(code, 1)
            self.assertIn("no longer works", said)
            self.assertIn("deploy/space-key.md", said)
        self.assertEqual(self.key(502)[0], 2)  # GitHub is down: nobody is asked for a new key

    def test_a_file_is_in_one_repository_only(self):
        here, other = self.dir / "a", self.dir / "b"
        (here / "deploy").mkdir(parents=True)
        (other / "mcp-server/rooms").mkdir(parents=True)
        script = here / "deploy/space.sh"
        script.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        subprocess.run(["git", "init", "-q", other], check=True)
        self.assertEqual(self.sh("lay", str(other), script=script)[0], 1)  # nothing there
        (other / "mcp-server/rooms/a b.ts").write_text("x")
        (other / "README.md").write_text("x")
        subprocess.run(["git", "-C", other, "add", "-A"], check=True)
        self.assertEqual(self.sh("lay", str(other), script=script)[0], 0)
        self.assertEqual((here / "mcp-server/rooms/a b.ts").read_text(), "x")
        self.assertFalse((here / "README.md").exists())
        code, said = self.sh("lay", str(other), script=script)
        self.assertEqual(code, 1)
        self.assertIn("in both repositories", said)

    def test_public_logs_show_counts_and_notices_but_no_code(self):
        code, said = self.sh(
            "quiet",
            "sh",
            "-c",
            "echo '::error::const secret = 1'; echo 'const secret = 1'; echo '[ERROR] at const secret [code: 10001]'; echo 'Tests  are const secret'; echo '::error file=a.ts::const secret'; echo '::warning::no bucket'; echo '      Tests  3 passed (3)'; echo oops >&2; exit 4",
        )
        self.assertEqual(code, 4)
        self.assertNotIn("secret", said)
        self.assertEqual(said.split("\n")[:2], ["[code: 10001]", "      Tests  3 passed (3)"])
        self.assertIn("::warning::no bucket", self.sh("notes", "echo", "::warning::no bucket")[1])
        flows = "".join(f.read_text(encoding="utf-8") for f in (SCRIPT.parents[1] / ".github/workflows").glob("*.yml"))
        self.assertEqual(
            set(re.findall(r"space\.sh notes (\S+ \S+)", flows)),
            {"python3 deploy.py", "python3 keys/deploy.py", "python3 backup.py"},
        )

    def test_the_live_version_is_one_exact_commit(self):
        (self.dir / "deploy").mkdir()
        script = self.dir / "deploy/space.sh"
        script.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        for text, code in (("a" * 40 + "\n", 0), ("main", 1), ("abc1234", 1), ("", 1)):
            (self.dir / "deploy/space-version").write_text(text)
            self.assertEqual(self.sh("version", script=script)[0], code, text)
        self.assertEqual(self.sh("version")[0], 0)

    def test_nothing_of_the_space_code_is_kept_here(self):
        root = SCRIPT.parents[1]
        kept = subprocess.run(
            [
                "git",
                "-C",
                root,
                "ls-files",
                "mcp-server/rooms",
                "mcp-server/owner",
                "mcp-server/keys",
                "mcp-server/src/custody*",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
        self.assertEqual(kept, ["mcp-server/keys/explorer.json", "mcp-server/keys/plans.json"])


if __name__ == "__main__":
    unittest.main()
