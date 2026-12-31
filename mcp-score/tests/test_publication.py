"""Offline production, recovery and publication checks."""

import base64
import contextlib
import io
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import build
import claims
import daily_archive
import history
import mirror_daily
import publication as P
import rebuild_store as store
import score
import verify_daily as V
from test_score import NPM, entry, gh, npm_sig


DAY = "2026-12-16"
AT = DAY + "T10:00:00Z"
NAME = "io.github.alice/tool"


class Publication(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.ledger = self.root / "ledger"
        self.data = self.root / "data"
        self.site = self.root / "site"
        key = base64.b64encode(Ed25519PrivateKey.generate().private_bytes_raw()).decode()
        self.enterContext(
            patch.dict(
                os.environ,
                GITHUB_RUN_ID="100",
                GITHUB_RUN_ATTEMPT="3",
                GITHUB_SHA="a" * 40,
                SYNTHFIDE_SIGNING_KEY=key,
                TRIALS_ONLY="false",
                LEDGER_PRIVATE_KEY="",
                TARGET_CHAIN="",
            )
        )
        self.data.mkdir()
        old = "2026-06-15T12:00:00Z"
        reg = [entry(packages=NPM, updated=old)]
        sig = {NAME: {"checked_at": AT, "github": gh(pushed_at=old), "packages": [npm_sig(last_release=old)]}}
        for filename, value in (("registry", reg), ("signals", sig), ("osv", {})):
            (self.data / (filename + ".json")).write_bytes(V.encode(value))
        self.ledger.mkdir()
        digest = P.bind(self.ledger, self.data, DAY, AT, {"registry": 1, "scan": 2, "osv": 1})
        history.update(self.ledger / "history", reg, sig, DAY, now=score.scoring_time(AT), inputs_sha256=digest)
        daily_archive.append(self.ledger, "a" * 40)
        self.index = (self.ledger / "archive/chain.jsonl").read_bytes()

    def download(self, args, check):
        self.assertEqual(args[3:6], ["100", "-n", "rebuild-3"])
        for path in self.data.iterdir():
            shutil.copyfile(path, Path(args[-1], path.name))

    def backup(self, ledger, record, folder, *, save_from):
        for name in record["files"]:
            shutil.copyfile(save_from / name, folder / name)
        return True

    def private_store(self):
        saved = {}

        def transport(repo, action, *args, **kwargs):
            if action == "ls-remote":
                return "stored" if args[-1] in saved else ""
            if action == "push":
                ref = args[-1].split(":")[-1]
                saved[ref] = {p.relative_to(repo).as_posix(): p.read_bytes() for p in repo.rglob("*") if p.is_file()}
            if action == "fetch":
                self.parts = saved[args[-1]]
            if action == "ls-tree":
                return "\n".join(self.parts)
            return "offline"

        self.enterContext(patch.dict(os.environ, LEDGER_PRIVATE_KEY="offline"))
        self.enterContext(patch.object(store.R, "connect", return_value=("private", {})))
        self.enterContext(patch.object(store.R, "git", side_effect=transport))
        self.enterContext(patch.object(V, "original", side_effect=lambda repo, rev, name: self.parts[name]))
        self.enterContext(patch.object(store, "BLOCK", 32))
        return saved

    def test_expired_artifacts_restore_from_private_readback_and_reject_damage(self):
        saved = self.private_store()
        daily_archive.publish(self.ledger, self.site)
        P.stamp(self.ledger, self.site)
        with patch.object(P.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "gh")) as download:
            P.stage(self.ledger, self.site, self.data)
            self.assertIn("refs/heads/rebuild/" + V.digest((self.ledger / "rebuild.json").read_bytes()), saved)
            target = self.root / "fresh"
            self.assertEqual(P.restore(self.ledger, target, DAY, P.pending(self.ledger)["chain"]), AT)
            self.assertEqual(P.fingerprints(target), P.fingerprints(self.data))
            self.parts.pop("signals.json/00000000.gz")
            with self.assertRaisesRegex(ValueError, "Scan files differ"):
                P.restore(self.ledger, target, DAY)
            self.assertEqual(P.fingerprints(target), P.fingerprints(self.data))
            download.assert_not_called()

    def test_storage_round_trip_includes_optional_inputs_and_empty_files(self):
        for name in P.INPUTS[3:]:
            path = self.data / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"" if name.endswith(".gz") else V.encode({"input": name}))
        files = P.fingerprints(self.data)
        tree = self.root / "parts"
        dest = self.root / "destination"
        store.pack(self.data, files, tree)
        paths = [p.relative_to(tree).as_posix() for p in tree.rglob("*") if p.is_file()]
        store.unpack(dest, files, paths, lambda path: (tree / path).read_bytes())
        self.assertEqual(P.fingerprints(dest), files)

    def test_no_publication_reference_on_missing_key_write_failure_or_bad_readback(self):
        daily_archive.publish(self.ledger, self.site)
        P.stamp(self.ledger, self.site)
        with self.assertRaisesRegex(ValueError, "Private scan storage"):
            P.stage(self.ledger, self.site, self.data)
        self.private_store()
        with patch.object(store.R, "git", side_effect=OSError), self.assertRaises(OSError):
            P.stage(self.ledger, self.site, self.data)
        with patch.object(V, "original", return_value=b"changed"), self.assertRaisesRegex(ValueError, "inventory"):
            P.stage(self.ledger, self.site, self.data)
        self.assertIsNone(P.pending(self.ledger))

    def test_automatic_rebuild_after_receipt_still_checks_time_target_and_scores(self):
        self.private_store()
        self.site = self.root / "_site"
        daily_archive.publish(self.ledger, self.site)
        P.stamp(self.ledger, self.site)
        P.stage(self.ledger, self.site, self.data)
        target = V.digest(self.index)
        (self.ledger / "archive/mirrors.jsonl").write_bytes(V.encode({"published": target}))
        self.assertIsNone(P.pending(self.ledger))
        with self.assertRaisesRegex(ValueError, "Requested daily"):
            P.restore(self.ledger, self.data, DAY, "0" * 64)

        def cli(*args):
            output = io.StringIO()
            with patch.object(sys, "argv", ["publication.py", *args]), contextlib.redirect_stdout(output):
                runpy.run_path(str(HERE / "publication.py"), run_name="__main__")
            return output.getvalue().splitlines()

        os.environ.update(TARGET_CHAIN=target, CHECK_SCORES="")
        with contextlib.chdir(self.root):
            self.assertEqual(cli("restore", DAY), ["SCORE_AT=" + AT, "CHECK_SCORES=1"])
            data = self.root / "mcp-score/data"
            for at in (DAY + "T20:00:00Z", AT):
                build.main(
                    data / "registry.json",
                    data / "signals.json",
                    self.site,
                    True,
                    history_dir=self.ledger / "history",
                    now=score.scoring_time(at),
                )
                if at != AT:
                    with self.assertRaisesRegex(ValueError, "scores differ"):
                        cli("stamp")
                    self.assertFalse(P.matches(self.site, self.index))
                else:
                    cli("stamp")
                    self.assertTrue(P.matches(self.site, self.index))

    def test_stamp_checks_each_earlier_edition_and_its_chain(self):
        archive = self.ledger / "archive"
        version = V.digest(self.index)
        folder = archive / "versions" / version
        folder.mkdir(parents=True)
        names = [DAY + ".json", DAY + ".json.sig", V.PUBLIC, "chain.jsonl"]
        for name in names:
            shutil.copyfile(archive / name, folder / name)
        (archive / "versions.jsonl").write_bytes(V.encode({"date": DAY, "version": version, "chain": version}))
        for name in names:
            (archive / name).unlink()
        daily_archive.append(self.ledger, "b" * 40)
        daily_archive.publish(self.ledger, self.site)
        dest = self.site / "mcp/archive"
        P.stamp(self.ledger, self.site)
        for path in [dest / "versions" / version / name for name in names] + [dest / "editions.json"]:
            good = path.read_bytes()
            for damaged in (None, b"[]"):
                if damaged is None:
                    path.unlink()
                else:
                    path.write_bytes(damaged)
                with self.assertRaises((ValueError, OSError)):
                    P.stamp(self.ledger, self.site)
                self.assertFalse((dest / "chain.sha256").exists())
                path.write_bytes(good)
        P.stamp(self.ledger, self.site)

        wrong = "0" * 64
        (dest / "versions" / version).rename(dest / "versions" / wrong)
        for base in (dest, archive):
            (base / "versions.jsonl").write_bytes(V.encode({"date": DAY, "version": wrong, "chain": version}))
        (dest / "editions.json").write_bytes(V.encode(daily_archive.editions(archive)))
        with self.assertRaisesRegex(ValueError, "Earlier list differs"):
            P.stamp(self.ledger, self.site)

    def test_failed_attempt_cannot_replace_successful_or_partial_rerun_inputs(self):
        original = P.binding(self.ledger, DAY)
        self.assertEqual(
            {k: v["attempt"] for k, v in original["producers"].items()},
            {"registry": 1, "scan": 2, "osv": 1, "settle": 3},
        )
        os.environ.update(GITHUB_RUN_ID="101", GITHUB_RUN_ATTEMPT="1")
        self.assertEqual(P.marker(self.ledger, DAY)["run"], 100)
        target = self.root / "restored"
        with patch.object(P.subprocess, "run", side_effect=self.download):
            self.assertEqual(P.restore(self.ledger, target, DAY), AT)
            for name in original["files"]:
                path = self.data / name
                good = path.read_bytes()
                path.write_bytes(b"partial")
                with self.assertRaisesRegex(ValueError, "Scan files differ"):
                    P.restore(self.ledger, target, DAY)
                self.assertEqual((target / name).read_bytes(), good)
                path.write_bytes(good)
        with patch.object(score, "RULES_VERSION", "another"), patch.object(P.subprocess, "run") as fetch:
            with self.assertRaises(ValueError):
                P.restore(self.ledger, target, DAY)
            fetch.assert_not_called()

    def test_wrong_success_marker_refuses_before_downloading_inputs(self):
        marker = dict(P.marker(self.ledger, DAY), attempt=1)
        (self.ledger / "last-full-success.json").write_bytes(V.encode(marker))
        with patch.dict(os.environ, TRIALS_ONLY="true"), patch.object(P.subprocess, "run") as fetch:
            with self.assertRaisesRegex(ValueError, "Completed scan differs"):
                P.restore(self.ledger, self.root / "restored", DAY)
            fetch.assert_not_called()

    def test_signed_snapshot_rejects_swapped_time_or_producer(self):
        original = P.binding(self.ledger, DAY)
        for record in (dict(original, score_at=DAY + "T21:00:00Z"), dict(original, producers={})):
            (self.ledger / "rebuild.json").write_bytes(V.encode(record))
            with self.assertRaisesRegex(ValueError, "Scan does not match"):
                P.binding(self.ledger, DAY)

    def test_threshold_crossing_uses_original_instant_and_compares_actual_pages(self):
        target = self.root / "restored"
        with patch.object(P.subprocess, "run", side_effect=self.download):
            at = P.restore(self.ledger, target, DAY)

        def render(instant):
            build.main(
                target / "registry.json",
                target / "signals.json",
                self.site,
                True,
                history_dir=self.ledger / "history",
                now=score.scoring_time(instant),
            )

        render(DAY + "T20:00:00Z")
        with self.assertRaisesRegex(ValueError, "scores differ"):
            P.check_scores(self.ledger, self.site)
        render(at)
        P.check_scores(self.ledger, self.site)
        page = self.site / "mcp/api" / (NAME + ".json")
        actual = json.loads(page.read_bytes())
        for field in ("status", "coverage", "rules", "score"):
            page.write_bytes(V.encode({**actual, field: None}))
            with self.assertRaisesRegex(ValueError, "checks differ"):
                P.check_scores(self.ledger, self.site)

    def test_failed_build_and_late_quick_cannot_advance_publication(self):
        daily_archive.publish(self.ledger, self.site)
        with self.assertRaises(ValueError):
            P.stage(self.ledger, self.site, self.data)
        self.assertIsNone(P.pending(self.ledger))
        P.stamp(self.ledger, self.site)
        self.assertTrue(P.matches(self.site, self.index))
        self.assertFalse(P.matches(self.site, self.index + b"changed"))
        (self.site / "mcp/archive/chain.jsonl").write_bytes(b"changed")
        self.assertFalse(P.matches(self.site, self.index))
        with self.assertRaises(ValueError):
            P.stage(self.ledger, self.site, self.data)
        self.assertIn("valid signature", V.verify(DAY, self.ledger))

    def test_recovery_remains_due_until_the_right_publication_is_confirmed(self):
        daily_archive.publish(self.ledger, self.site)
        P.stamp(self.ledger, self.site)
        with patch.object(P, "private_inputs", side_effect=self.backup):
            P.stage(self.ledger, self.site, self.data)
        log = self.ledger / "archive/mirrors.jsonl"
        log.write_bytes(V.encode({"published": "b" * 64}))
        for _ in range(2):
            self.assertEqual(P.pending(self.ledger)["run"], 100)
        mirror_daily.queue_published(self.ledger / "archive", V.digest(self.index), log)
        self.assertIsNone(P.pending(self.ledger))

    def test_only_positive_scan_network_evidence_allows_settlement(self):
        for ok in ("", "0", "1"):
            out = io.StringIO()
            with (
                patch.dict(os.environ, MCP_OFFICIAL="1", SCAN_STARTED=AT, SITE_NET_OK=ok),
                contextlib.redirect_stdout(out),
            ):
                claims.main(self.ledger / "claims.json", self.data / "registry.json", self.data / "signals.json")
            self.assertIn("settled: " + str(ok == "1"), out.getvalue())

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_archive_picker_never_combines_different_signatures(self):
        script = (HERE / "archive.html").read_text(encoding="utf-8").split("<script>")[-1].split("</script>")[0]
        fixture = r"""
const assert = require('node:assert/strict');
const nodes = {day: {disabled: true, options: [], add(opt) {
    this.options.push(opt);
    if (!this.value) this.select(0);
}, select(i) {this.selectedOptions = [this.options[i]]; this.value = this.options[i].value;}}};
const document = {getElementById(id) {return nodes[id] ||= {removeAttribute(name) {delete this[name];}};}};
class Option {constructor(label, value) {this.label = label; this.value = value; this.dataset = {};}}
const date = '2026-12-16', old = 'a'.repeat(64), current = 'b'.repeat(64);
const editions = [{date, version:current, signed:true}, {date, version:old, earlier:true, signed:true}];
const files = [date + '.json', date + '.json.sig', 'chain.jsonl', 'ed25519.pub'];
const logs = files.map(file => ({date, file, version:old,
  url:'https://web.archive.org/web/20261216111111/https://synthfide.com/mcp/archive/' + file}));
logs.push({...logs[0], version:current, url:logs[0].url.replace('111111','222222')});
const fetch = async url => ({ok:true, json:async () => editions, text:async () => logs.map(r=>JSON.stringify(r)).join('\n')});
"""
        checks = """
Promise.all([dates, mirrors]).then(async () => {
    assert.equal(day.value, current);
    assert.ok(get('mirrorCheck').hidden);
    assert.ok(get('mList').href.includes('222222'));
    assert.equal(get('mSig').href, undefined);
    day.select(1);
    await choose();
    assert.equal(get('mirrorCheck').hidden, false);
    assert.ok(get('mirrorCmd').textContent.includes('--version ' + old));
    assert.ok(!get('mirrorCmd').textContent.includes('222222'));
    assert.equal(get('rekor').href, 'versions/' + old + '/' + date + '.json.rekor');
});
"""
        subprocess.run(["node", "-e", fixture + script + checks], check=True)

    def test_both_guides_describe_same_day_repeats_and_saved_versions(self):
        for name, words in [
            (
                "README.md",
                (
                    "repeat the exercises",
                    "original scoring time",
                    "Once the new version is published",
                    "earlier version",
                ),
            ),
            ("README.zh.md", ("再做一次练习", "原来的评分时间", "新版发布后", "早前版本")),
        ]:
            text = (HERE / name).read_text(encoding="utf-8")
            for word in words:
                self.assertIn(word, text)
