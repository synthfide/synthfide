import runpy
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
release = runpy.run_path(str(ROOT / "deploy/account-release.py"))


class AccountRelease(unittest.TestCase):
    def test_only_an_explicit_matching_pair_selects_account_mode(self):
        base, version = "a" * 40, "b" * 40
        select = release["select"]
        self.assertEqual(select(base, None), (base, False))
        self.assertEqual(select(base, base + " " + version), (version, True))
        for bad in ("", "main", version + " " + base, base + " branch"):
            with self.assertRaises(SystemExit):
                select(base, bad)

    def test_unrelated_changes_stop_before_deployment(self):
        with patch("subprocess.check_output", side_effect=[b"b"*40, b"", b"unrelated\0"]):
            with self.assertRaisesRegex(SystemExit, "unrelated"):
                release["verify"]("unused", "a"*40, "b"*40)

    def test_account_mode_does_not_run_the_room_deploy_step(self):
        flow = (ROOT / ".github/workflows/keys-worker.yml").read_text(encoding="utf-8")
        self.assertIn("ACCOUNT_ONLY: ${{ steps.space.outputs.account_only }}", flow)
        step = flow.split("- name: Deploy the spaces", 1)[1].split("- name:", 1)[0]
        self.assertIn("if: steps.space.outputs.account_only == '0'", step)
        self.assertIn("python3 keys/deploy.py spaces", step)
        self.assertEqual(flow.count("python3 deploy/account-release.py .space"), 2)
