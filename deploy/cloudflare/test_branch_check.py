import shutil
import pathlib, subprocess, tempfile, unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "branch-check.sh"


class BranchCheckTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.git("init", "-q", "-b", "main")
        self.commit("README.md")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=self.dir.name,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def commit(self, name, remove=False):
        path = pathlib.Path(self.dir.name, name)
        if remove:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x\n")
        self.git("add", "-A")
        self.git("commit", "-qm", name)

    def look(self):
        done = subprocess.run(
            [shutil.which("bash"), SCRIPT.as_posix(), "list"], cwd=self.dir.name, capture_output=True, text=True
        )
        return done.returncode, [line.split(" ", 1)[1] for line in done.stdout.splitlines()]

    def test_clean_branches_pass(self):
        self.commit("mcp-server/keys/plans.json")  # stays public
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertEqual(self.look(), (0, []))

    def test_found_even_when_removed_later(self):
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        for name, file in (
            ("a/rooms", "mcp-server/rooms/room.ts"),
            ("b", "mcp-server/owner/x.mjs"),
            ("c", "mcp-server/keys/owner.ts"),
        ):
            self.git("checkout", "-q", "--detach", self.base)
            self.commit(file)
            self.commit(file, remove=True)
            self.git("update-ref", "refs/remotes/origin/" + name, "HEAD")
        self.git("update-ref", "refs/pull/7/head", "HEAD")
        self.assertEqual(self.look(), (0, ["pull 7", "branch a/rooms", "branch b", "branch c"]))

    def test_found_when_a_merge_dropped_the_file(self):
        self.commit("mcp-server/rooms/room.ts")
        old = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "--detach", self.base)
        self.commit("other.txt")
        self.git("merge", "-q", "-s", "ours", "-m", "merge", old)
        self.git("update-ref", "refs/remotes/origin/merged", "HEAD")
        self.assertEqual(self.look(), (0, ["branch merged"]))

    def test_takes_down_only_the_commit_it_looked_at(self):
        with tempfile.TemporaryDirectory() as far:
            subprocess.run(["git", "clone", "-q", "--bare", self.dir.name, far], check=True, capture_output=True)
            self.git("remote", "add", "origin", far)
            self.commit("mcp-server/rooms/room.ts")
            for name in ("old", "mcp-data#old", "fixed", "mcp-data"):
                self.git("push", "-q", "origin", "HEAD:refs/heads/" + name)
            self.git("fetch", "-q", "origin")
            found = subprocess.run(
                [shutil.which("bash"), SCRIPT.as_posix(), "list"], cwd=self.dir.name, capture_output=True, text=True
            ).stdout
            pathlib.Path(self.dir.name, "found").write_text(found, newline="\n")
            self.git("push", "-qf", "origin", self.base + ":refs/heads/fixed")  # put right in the meantime
            done = subprocess.run(
                [shutil.which("bash"), SCRIPT.as_posix(), "down", "found"],
                cwd=self.dir.name,
                capture_output=True,
                text=True,
            )
            left = subprocess.run(
                ["git", "branch", "--format=%(refname:short)"], cwd=far, capture_output=True, text=True
            ).stdout.split()
        self.assertEqual((done.returncode, left), (3, ["fixed", "main", "mcp-data"]))
        self.assertIn("taken down / 已撤下: 2; left / 仍需处理: 2", done.stdout)

    def test_nothing_fetched_is_an_error(self):
        self.assertEqual(self.look()[0], 1)


if __name__ == "__main__":
    unittest.main()
