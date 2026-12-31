"""Daily records, offline. 每日记录离线测试。"""

import base64
import contextlib
import io
import json
import os
from http.client import IncompleteRead
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import daily_archive as A
import history as H
import mirror_daily as M
import verify_daily as V

DAYS = ["2026-12-17", "2026-12-18", "2026-12-19"]
REV = "ab" * 20


def receipt(raw):
    header = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94\x01\x08"
    return header + bytes.fromhex(V.digest(raw)) + bytes.fromhex("000588960d73d719010164")


class Daily(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.history, self.archive = self.root / "history", self.root / "archive"
        (self.history / "snapshots").mkdir(parents=True)
        self.index = self.archive / "chain.jsonl"
        self.last = None
        self.versions = {}
        self.secret = base64.b64encode(Ed25519PrivateKey.generate().private_bytes_raw()).decode()
        env = patch.dict(os.environ, SYNTHFIDE_SIGNING_KEY="")
        env.start()
        self.addCleanup(env.stop)

    def add(self, day, signed=False):
        self.last = H.commit(
            str(self.history), day, "1.1", {"a": {"score": len(day)}}, [{"date": day, "server": "a"}], self.last
        )
        revision = REV if not self.versions else f"{len(self.versions):040x}"
        self.versions[revision] = {n: (self.history / n).read_bytes() for n in V.paths(day)}
        with patch.dict(os.environ, SYNTHFIDE_SIGNING_KEY=self.secret if signed else ""):
            A.append(self.root, revision)
        return self.archive / (day + ".json")

    def remote(self, url, timeout):
        try:
            if url.startswith(V.ARCHIVE):
                return (self.archive / url.removeprefix(V.ARCHIVE)).open("rb")
            self.assertTrue(url.startswith(V.DATA))
            revision, name = url.removeprefix(V.DATA).split("/history/")
            if revision == "mcp-data":
                return (self.history / name).open("rb")
            return io.BytesIO(self.versions[revision][name])
        except FileNotFoundError:
            raise HTTPError(url, 404, "missing", {}, None) from None

    def online(self, day, code=0):
        with patch.object(V, "urlopen", side_effect=self.remote), contextlib.redirect_stdout(io.StringIO()) as out:
            result = V.main([day])
        self.assertEqual(result, code, out.getvalue())
        self.assertIn(["一致 / MATCH", "不一致 / MISMATCH", "无法核实"][code], out.getvalue())
        return out.getvalue()

    def check(self, target, code=0, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            result = V.main([str(target), "--ledger", str(self.root), *args])
        self.assertEqual(result, code, out.getvalue())
        self.assertIn(["一致 / MATCH", "不一致 / MISMATCH", "无法核实"][code], out.getvalue())
        return out.getvalue()

    def test_save_only_the_published_signed_head_and_record_each_attempt_once(self):
        self.add(DAYS[0])
        log = self.archive / "mirrors.jsonl"
        with patch.object(M, "save") as save, patch.object(M.time, "sleep") as sleep:
            M.mirror(self.archive, V.digest(self.index.read_bytes()))
            self.assertFalse(log.exists())
            manifest = self.add(DAYS[1], signed=True)
            with self.assertRaisesRegex(ValueError, "published list"):
                M.mirror(self.archive, "0" * 64)
            save.assert_not_called()
            prefix = V.WAYBACK + "/web/20261218010101/" + V.ARCHIVE
            files = [manifest.name, manifest.name + ".sig", "chain.jsonl", V.PUBLIC]
            save.side_effect = [
                ({"error": "http_429"}, 65),
                ({"url": prefix + files[0]}, 0),
                TimeoutError("private detail"),
                OSError("private detail"),
                ({"url": prefix + files[2]}, 0),
                ({"url": prefix + files[3]}, 0),
            ]
            before = self.index.read_bytes()
            M.mirror(self.archive, V.digest(before))
            original = log.read_bytes()
            M.mirror(self.archive, V.digest(before))
            self.assertEqual(log.read_bytes(), original)
            self.assertEqual(self.index.read_bytes(), before)
            self.assertNotIn(b"private detail", original)
            self.assertNotIn(self.secret.encode(), original)
            rows = [json.loads(line) for line in original.splitlines()]
            self.assertEqual([r["date"] for r in rows], [DAYS[1]] * 6)
            self.assertEqual([r["file"] for r in rows], [files[0]] * 2 + [files[1]] * 2 + files[2:])
            self.assertEqual([r["attempt"] for r in rows], [1, 2, 1, 2, 1, 1])
            self.assertEqual([r["error"] for r in rows if "error" in r], ["http_429", "timeout", "network"])
            self.assertEqual([c.args[0] for c in sleep.call_args_list], [65, 21, 21, 21, 21])
            self.assertEqual(save.call_count, 6)

    def test_legacy_list_and_three_new_copies_share_only_the_original_version(self):
        day = DAYS[0]
        path = self.add(day, signed=True)
        version = V.digest(path.read_bytes())
        prefix = V.WAYBACK + "/web/20261217120304/" + V.ARCHIVE
        link = prefix + path.name
        log = self.archive / "mirrors.jsonl"
        log.write_bytes(V.encode({"date": day, "file": path.name, "url": link}))
        with (
            patch.object(M.time, "sleep"),
            patch.object(M, "save", side_effect=lambda n, b: ({"url": prefix + n}, 0)) as save,
        ):
            M.mirror(self.archive, V.digest(self.index.read_bytes()))
            self.assertEqual([c.args[0] for c in save.call_args_list], [path.name + ".sig", "chain.jsonl", V.PUBLIC])

        def download(url, optional=False):
            name = url.removeprefix(V.DATA + "mcp-data/archive/")
            p = self.archive / name
            return p.read_bytes() if p.exists() or not optional else None

        catalog = self.archive / "versions.jsonl"
        with patch.object(V, "download", side_effect=download):
            for data in (
                None,
                V.encode({"date": DAYS[1], "version": "a" * 64}),
                V.encode({"date": day, "version": version}) + V.encode({"date": day, "version": "b" * 64}),
            ):
                if data:
                    catalog.write_bytes(data)
                self.assertEqual(len(V.mirror_stamps(day, link)), 4)
            catalog.write_bytes(V.encode({"date": day, "version": "c" * 64}))
            with self.assertRaisesRegex(ValueError, "no matching set"):
                V.mirror_stamps(day, link)

    def test_long_cooldown_survives_a_redeploy_and_resumes_with_one_retry(self):
        self.add(DAYS[0], signed=True)
        published = V.digest(self.index.read_bytes())
        log = self.archive / "mirrors.jsonl"
        with patch.object(M, "save") as save, patch.object(M.time, "sleep"):
            save.side_effect = HTTPError("", 429, "private", {"Retry-After": "3600"}, None)
            M.mirror(self.archive, published)
            M.mirror(self.archive, published)
            save.assert_called_once()
            first = json.loads(log.read_bytes())
            self.assertEqual((first["error"], first["retry_after"]), ("replay_http_429", 3600))
            save.side_effect = ValueError("private")
            with patch.object(M.time, "time", return_value=M.time.time() + 3601):
                M.mirror(self.archive, published)
            self.assertEqual(save.call_count, 8)
            self.assertEqual(json.loads(log.read_bytes().splitlines()[1])["attempt"], 2)
            self.assertNotIn(b"private", log.read_bytes())

    def test_cooldown_resumes_across_days_without_relabelling_the_live_chain(self):
        old = self.add(DAYS[0], signed=True)
        log = self.archive / "mirrors.jsonl"
        now = M.time.time()
        with patch.object(M, "save") as save, patch.object(M.time, "sleep"), patch.object(M.time, "time") as clock:
            clock.return_value = now
            save.return_value = ({"error": "http_429"}, 3600)
            M.mirror(self.archive, V.digest(self.index.read_bytes()))
            middle = self.add(DAYS[1], signed=True)
            clock.return_value += 60
            M.mirror(self.archive, V.digest(self.index.read_bytes()))
            save.assert_called_once()
            self.assertEqual(
                json.loads(log.read_bytes().splitlines()[-1]),
                M.queued(DAYS[1], V.digest((self.archive / (DAYS[1] + ".json")).read_bytes())),
            )
            latest = self.add(DAYS[2], signed=True)
            clock.return_value += 86400
            save.side_effect = lambda name, expected: (
                {"url": V.WAYBACK + "/web/20261219010203/" + V.ARCHIVE + name},
                0,
            )
            published = V.digest(self.index.read_bytes())
            M.mirror(self.archive, published)
            M.mirror(self.archive, published)
            self.assertEqual(
                [c.args[0] for c in save.call_args_list],
                [
                    old.name,
                    old.name,
                    old.name + ".sig",
                    V.PUBLIC,
                    middle.name,
                    middle.name + ".sig",
                    V.PUBLIC,
                    latest.name,
                    latest.name + ".sig",
                    "chain.jsonl",
                    V.PUBLIC,
                ],
            )
            rows = [json.loads(line) for line in log.read_bytes().splitlines()]
            self.assertEqual([r["attempt"] for r in rows if r.get("file") == old.name], [1, 2])
            chains = [r for r in rows if r.get("file") == "chain.jsonl"]
            self.assertEqual([r["date"] for r in chains if "url" in r], [DAYS[2]])
            self.assertEqual([r["date"] for r in chains if r.get("error") == "chain_advanced"], DAYS[:2])

    def test_queue_only_records_a_signed_published_head(self):
        pending = self.root / "pending.jsonl"
        self.add(DAYS[0])
        unsigned = V.digest(self.index.read_bytes())
        self.add(DAYS[1], signed=True)
        with self.assertRaisesRegex(ValueError, "published list"):
            M.queue_published(self.archive, "0" * 64, pending)
        self.assertFalse(pending.exists())
        M.queue_published(self.archive, unsigned, pending)
        self.assertEqual(pending.read_bytes(), b"")

    def test_replaced_pending_mirror_recovers_a_published_day_that_never_started(self):
        log = self.archive / "mirrors.jsonl"
        pending = self.root / "pending.jsonl"
        self.add(DAYS[0], signed=True)
        with patch.object(M, "save") as save, patch.object(M.time, "sleep"), patch.object(M.time, "time") as clock:
            clock.return_value = 1000000
            save.return_value = ({"error": "http_429"}, 3600)
            M.mirror(self.archive, V.digest(self.index.read_bytes()))
            middle = self.add(DAYS[1], signed=True)
            published = V.digest(self.index.read_bytes())
            # The branch can advance before the publication is recorded. No middle-day worker runs.
            self.add(DAYS[2], signed=True)
            latest = V.digest(self.index.read_bytes())
            for fingerprint in (published, latest):
                M.queue_published(self.archive, fingerprint, pending)
                with log.open("ab") as dest:
                    dest.write(pending.read_bytes())
            save.assert_called_once()
            self.assertEqual(
                [json.loads(line) for line in log.read_bytes().splitlines()[1:]],
                [
                    M.queued(day, V.digest((self.archive / (day + ".json")).read_bytes()), fingerprint)
                    for day, fingerprint in zip(DAYS[1:], (published, latest))
                ],
            )

            clock.return_value += 86400
            save.side_effect = lambda name, expected: (
                {"url": V.WAYBACK + "/web/20261219010203/" + V.ARCHIVE + name},
                0,
            )
            M.mirror(self.archive, latest)
            completed = log.read_bytes()
            M.mirror(self.archive, latest)
            self.assertEqual(log.read_bytes(), completed)
            rows = [json.loads(line) for line in completed.splitlines()]
            self.assertEqual(
                [r["file"] for r in rows if r["date"] == DAYS[1] and "url" in r],
                [middle.name, middle.name + ".sig", V.PUBLIC],
            )
            chains = [r for r in rows if r.get("file") == "chain.jsonl"]
            self.assertEqual([r["date"] for r in chains if r.get("error") == "chain_advanced"], DAYS[:2])
            self.assertEqual([r["date"] for r in chains if "url" in r], [DAYS[2]])

    def test_anonymous_save_requires_an_exact_capture_and_matching_bytes(self):
        name = DAYS[0] + ".json"
        path = "/web/20261217120304/" + V.ARCHIVE + name
        with patch.object(M, "HTTPSConnection") as connect, patch.object(M, "replay") as replay:
            conn = connect.return_value
            response = conn.getresponse.return_value.__enter__.return_value
            for status, key, value in [(302, "Location", path), (200, "Content-Location", V.WAYBACK + path)]:
                response.status = status
                response.getheader.side_effect = {key: value}.get
                replay.return_value = b"daily"
                self.assertEqual(M.save(name, b"daily"), ({"url": V.WAYBACK + path}, 0))
                connect.assert_called_with("web.archive.org", timeout=60)
                self.assertEqual(conn.request.call_args.args, ("GET", "/save/" + V.ARCHIVE + name))
                self.assertEqual(list(conn.request.call_args.kwargs["headers"]), ["User-Agent"])
                replay.assert_called_with("20261217120304", name)
                self.assertEqual(M.save(name, b"other")[0]["error"], "content_differs")
            for location in ["", "/login", "https://other.invalid" + path, path + ".sig"]:
                response.getheader.side_effect = {"Location": location}.get
                with self.assertRaises(ValueError):
                    M.save(name, b"daily")
            response.status = 429
            response.getheader.side_effect = {"Retry-After": "60"}.get
            self.assertEqual(M.save(name, b"daily"), ({"error": "http_429"}, 60))
            self.assertEqual(M.retry_after("invalid"), 0)
            with patch.object(M.time, "time", return_value=0):
                self.assertEqual(M.retry_after("Thu, 01 Jan 1970 00:01:30 GMT"), 90)

    def test_raw_replay_rejects_redirects_even_to_the_same_file_on_another_day(self):
        base = V.WAYBACK + "/web/20261217120304id_/" + V.ARCHIVE
        url = base + "chain.jsonl"
        with patch.object(V, "build_opener") as opener:
            V.replay("20261217120304", "chain.jsonl")
            redirect = opener.call_args.args[0]().redirect_request
            for bad in [
                base + V.PUBLIC,
                V.ARCHIVE + "chain.jsonl",
                url.replace("id_", ""),
                "https://other.invalid/",
                url.replace("120304", "120330"),
                url.replace("20261217", "20261216"),
            ]:
                with self.assertRaisesRegex(ValueError, "redirect"):
                    redirect(Request(url), None, 302, "", {}, bad)

    def test_mirror_verifies_raw_copies_with_history_previous_signatures_and_time_proof(self):
        old = self.add(DAYS[0], signed=True)
        path = self.add(DAYS[1], signed=True)
        names = [path.name, path.name + ".sig", "chain.jsonl", V.PUBLIC]
        stamps = ["20261218120000", "20261218120021", "20261218131459", "20261218131520"]
        links = [f"{V.WAYBACK}/web/{stamp}/{V.ARCHIVE}{name}" for stamp, name in zip(stamps, names)]
        link = links[0]
        log = self.archive / "mirrors.jsonl"
        log.write_bytes(b"".join(V.encode({"date": DAYS[1], "file": n, "url": u}) for n, u in zip(names, links)))
        seen = []

        def original(url, timeout):
            self.assertTrue(url.startswith(V.DATA), url)
            return self.remote(url.replace(V.DATA + "mcp-data/archive/", V.ARCHIVE), timeout)

        def copied(url, timeout):
            name = url.split("/")[-1]
            self.assertEqual(url, links[names.index(name)].replace("/https:", "id_/https:"))
            seen.append(name)
            return self.remote(V.ARCHIVE + name, timeout)

        def run(*args):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                code = V.main([str(path), "--mirror", link, *args])
            return code, output.getvalue()

        with patch.object(V, "urlopen", side_effect=original) as github, patch.object(V, "build_opener") as opener:
            opener.return_value.open.side_effect = copied
            code, output = run()
            self.assertEqual(code, 0, output)
            self.assertIn("签名有效", output)
            self.assertEqual(set(seen), {"chain.jsonl", path.name, path.name + ".sig", V.PUBLIC})
            self.assertEqual(seen.count(V.PUBLIC), 1)
            fetched = {call.args[0] for call in github.call_args_list}
            for suffix in (".tsr", ".rekor", ".ots"):
                self.assertIn(V.DATA + "mcp-data/archive/" + path.name + suffix, fetched)
            log.write_bytes(b"")
            self.assertIn("no matching set", run()[1])
            self.assertEqual(run(*links[1:])[0], 0)
            self.assertEqual(run(*reversed(links[1:]))[0], 1)
            log.write_bytes(b"".join(V.encode({"date": DAYS[1], "file": n, "url": u}) for n, u in zip(names, links)))
            self.assertEqual(run("--time")[0], 1)
            self.assertEqual(run("--ledger", str(self.root))[0], 1)
            self.assertEqual(run("--key", str(self.archive / V.PUBLIC))[0], 0)
            for p in [
                old,
                path.with_suffix(".json.sig"),
                self.archive / V.PUBLIC,
                self.index,
                self.history / "snapshots" / (DAYS[0] + ".json.gz"),
            ]:
                before = p.read_bytes()
                p.write_bytes(b"wrong")
                self.assertEqual(run()[0], 1, p)
                p.write_bytes(before)
            opener.return_value.open.side_effect = TimeoutError()
            self.assertEqual(run()[0], 2)
            opener.return_value.open.side_effect = copied
            self.add(DAYS[2], signed=True)
            self.assertIn("another date", run()[1])
            with self.assertRaises(ValueError):
                V.verify(DAYS[0], mirror=link)

    def test_historical_mirror_reports_newer_records_without_claiming_site_lag(self):
        path = self.add(DAYS[1], signed=True)
        names = [path.name, path.name + ".sig", "chain.jsonl", V.PUBLIC]
        saved = {name: (self.archive / name).read_bytes() for name in names}
        links = [V.WAYBACK + "/web/20261218120000/" + V.ARCHIVE + name for name in names]
        self.add(DAYS[2], signed=True)
        self.assertIn("MATCH", self.online(DAYS[2]))
        with (
            patch.object(
                V,
                "urlopen",
                side_effect=lambda u, timeout: self.remote(u.replace(V.DATA + "mcp-data/archive/", V.ARCHIVE), timeout),
            ),
            patch.object(V, "replay", side_effect=lambda stamp, name: saved[name]),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(V.main([DAYS[1], "--mirror", *links]), 0, output.getvalue())
            result = output.getvalue()
            self.assertIn("MATCH", result)
            self.assertIn("mcp-data has newer records / 当前分支已有更新日期的记录，最新日期为 " + DAYS[2], result)
            self.assertNotIn("发布尚未同步", result)
            self.assertNotIn("mcp-data ahead", result)
            (self.history / "events.jsonl").write_bytes(b"")
            self.assertEqual(V.main([DAYS[1], "--mirror", *links]), 1)
            self.assertIn("events.jsonl", output.getvalue())

    def test_mirror_runs_only_after_live_deployment_with_separate_permissions(self):
        workflow = (HERE.parent / ".github/workflows/site-cloudflare.yml").read_text(encoding="utf-8")
        deploy, rest = workflow.split("\n  queue:\n")
        queue, job = rest.split("\n  mirror:\n")
        self.assertLess(deploy.index("Check every route"), deploy.index("id: live"))
        live = deploy.split("id: live")[1]
        for text in (
            "github.event_name != 'pull_request'",
            "github.ref == 'refs/heads/main'",
            "steps.fresh.outputs.stale != 'true'",
            '[ "$h" = synthfide.com ]',
            "_site/mcp/archive/chain.jsonl",
        ):
            self.assertIn(text, live)
        self.assertIn("needs: deploy", queue)
        self.assertNotIn("concurrency:", queue)
        self.assertNotIn("continue-on-error:", queue)
        self.assertIn('mirror_daily.py --queue ledger/archive "$PUBLISHED" "$RUNNER_TEMP/queued.jsonl"', queue)
        self.assertIn('bash ../mcp-score/push_ledger.sh "$RUNNER_TEMP/queued.jsonl"', queue)
        self.assertIn("needs: [deploy, queue]", job)
        for writer in (queue, job):
            self.assertIn("if: needs.deploy.outputs.archive != ''", writer)
            self.assertIn("PUBLISHED: ${{ needs.deploy.outputs.archive }}", writer)
            self.assertIn("ref: mcp-data", writer)
            self.assertNotIn("secrets.", writer)
        step = next(s for s in job.split("      - name: ") if "mirror_daily.py" in s)
        self.assertIn("continue-on-error: true", step)
        self.assertIn('bash ../mcp-score/push_ledger.sh "$RUNNER_TEMP/new-mirrors.jsonl"', job)
        self.assertIn('"$RUNNER_TEMP/new-mirrors.jsonl"', step)

    def test_mirror_cooldown_does_not_hold_the_deployment_queue(self):
        workflow = (HERE.parent / ".github/workflows/site-cloudflare.yml").read_text(encoding="utf-8")
        top, jobs = workflow.split("\njobs:\n")
        self.assertNotIn("\nconcurrency:", top)
        deploy, rest = jobs.split("\n  queue:\n")
        mirror = rest.split("\n  mirror:\n")[1]
        for job, group in [(deploy, "site-cloudflare"), (mirror, "site-cloudflare-mirror")]:
            self.assertIn(f"    concurrency:\n      group: {group}\n      cancel-in-progress: false", job)
        self.assertNotIn("mirror_daily.py", deploy)

    def test_unsigned_repeat_exact_bytes_and_no_secret(self):
        path = self.add(DAYS[0])
        raw = path.read_bytes()
        expected = {
            "date": DAYS[0],
            "rules": "1.1",
            "revision": REV,
            "previous_sha256": None,
            "key_sha256": None,
            "files": {n: V.digest((self.history / n).read_bytes()) for n in V.paths(DAYS[0])},
        }
        self.assertEqual(raw, (json.dumps(expected, sort_keys=True, separators=(",", ":")) + "\n").encode())
        self.assertIn("未签名", self.check(path))
        self.assertFalse((self.archive / V.PUBLIC).exists())
        self.assertFalse(path.with_suffix(".json.sig").exists())
        path.unlink()
        self.index.unlink()
        A.append(self.root, REV)
        self.assertEqual(path.read_bytes(), raw)
        A.append(self.root, "cd" * 20)
        self.assertEqual(self.index.read_bytes(), raw)
        self.check(DAYS[0], 1, "--key", "saved.pub")
        self.check(DAYS[0], 1, "--time")
        with patch.dict(os.environ, SYNTHFIDE_SIGNING_KEY="bad"):
            with self.assertRaisesRegex(ValueError, "SYNTHFIDE_SIGNING_KEY"):
                A.signing_key()

    def test_unsigned_commands_and_downloaded_script(self):
        day = DAYS[0]
        H.commit(str(self.history), day, "1.1", {}, [], None)
        site = self.root / "site"
        tool = [sys.executable, str(HERE / "daily_archive.py")]
        subprocess.run([*tool, "append", str(self.root), REV], check=True)
        subprocess.run([*tool, "publish", str(self.root), str(site)], check=True)
        dest = site / "mcp" / "archive"
        result = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", "verify_daily.py", day + ".json", "--ledger", str(self.root)],
            cwd=dest,
            capture_output=True,
            check=True,
        )
        self.assertIn("一致 / MATCH", result.stdout.decode())
        self.assertFalse((dest / V.PUBLIC).exists())
        self.assertFalse(list(dest.glob("*.sig")))

    def test_all_files_and_earlier_snapshot(self):
        for day in DAYS:
            path = self.add(day)
        self.check(path)
        for name in [*V.paths(day), f"snapshots/{DAYS[0]}.json.gz"]:
            target = self.history / name
            raw = target.read_bytes()
            target.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
            self.assertIn(name, self.check(day, 1))
            target.write_bytes(raw)
        target.unlink()
        self.check(day, 1)

    def test_missing_day_swapped_days_broken_link_and_format(self):
        files = [self.add(d) for d in DAYS]
        a, b, c = [f.read_bytes() for f in files]
        self.assertEqual(json.loads(b)["previous_sha256"], V.digest(a))
        self.assertEqual(json.loads(c)["previous_sha256"], V.digest(b))
        for data in (
            b + c,
            a + c,
            b + a + c,
            a + a + c,
            a + b + c.replace(V.digest(b).encode(), b"0" * 64),
            a + b + c.replace(b'":', b'": '),
            a + b + c.rstrip(),
        ):
            self.index.write_bytes(data)
            self.check(DAYS[-1], 1)
        self.index.write_bytes(a + b)
        self.assertIn("历史末尾", self.check(DAYS[1], 1))
        self.index.write_bytes(a + b + c)
        files[1].unlink()
        self.check(DAYS[-1], 1)
        with self.assertRaises(ValueError):
            A.append(self.root, REV)

    def test_real_gap_even_with_a_valid_link(self):
        first = self.add(DAYS[0], True)
        path = self.add(DAYS[2], True)
        self.assertIn("缺少日期 2026-12-18", self.check(path))
        self.assertFalse((self.archive / (DAYS[1] + ".json")).exists())
        self.add("2026-12-20", True)
        for day in (DAYS[0], DAYS[2], "2026-12-20"):
            output = self.online(day)
            self.assertIn("缺少日期 2026-12-18", output)
            self.assertIn("签名有效", output)
        self.assertIn("存档中没有这一天", self.online(DAYS[1], 1))
        self.versions[REV]["events.jsonl"] += b"x"
        self.assertIn("events.jsonl", self.online(DAYS[0], 1))
        first.with_suffix(".json.sig").write_bytes(b"broken")
        output = self.online(DAYS[0], 1)
        self.assertIn("签名或公钥不符", output)
        self.assertIn("缺少日期 2026-12-18", output)

    def test_online_earlier_snapshot_manifest_and_signature_changed_or_missing(self):
        first, _, _ = [self.add(d, True) for d in DAYS]
        self.assertIn("存档日期连续", self.online(DAYS[2]))
        for path in (self.history / "snapshots" / (DAYS[0] + ".json.gz"), first, first.with_suffix(".json.sig")):
            with self.subTest(file=path.name):
                raw = path.read_bytes()
                path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
                self.assertIn(DAYS[0], self.online(DAYS[2], 1))
                path.unlink()
                self.assertIn(path.name, self.online(DAYS[2], 1))
                path.write_bytes(raw)

    def test_online_branch_ahead_truncated_or_rewritten(self):
        self.add(DAYS[0], True)
        self.add(DAYS[1], True)
        manifest = self.history / "manifest.jsonl"
        published = manifest.read_bytes()
        self.assertNotIn("发布尚未同步", self.online(DAYS[1]))
        for day in (DAYS[2], "2026-12-20"):
            self.last = H.commit(str(self.history), day, "1.1", {}, [{"date": day}], self.last)
            for target in DAYS[:2]:
                self.assertIn("发布尚未同步，分支已到 " + day, self.online(target))
        latest = manifest.read_bytes()
        for changed in (
            published.splitlines(keepends=True)[0],
            latest.replace(b"1.1", b"1.2", 1),
            latest[:-1],
            latest.replace(self.last["chain"].encode(), b"0" * 64),
            latest.replace(b"2026-12-20", b"2026-12-19"),
            published + b"{}\n",
        ):
            with self.subTest(tail=changed[-50:]):
                manifest.write_bytes(changed)
                self.assertNotIn("发布尚未同步", self.online(DAYS[1], 1))
        manifest.write_bytes(latest)
        self.versions[next(reversed(self.versions))]["manifest.jsonl"] += b"x"
        self.assertIn("历史末尾", self.online(DAYS[0], 1))

    def test_branch_ahead_with_truncated_events(self):
        self.add(DAYS[0], True)
        self.last = H.commit(str(self.history), DAYS[1], "1.1", {}, [{"date": DAYS[1]}], self.last)
        (self.history / "events.jsonl").write_bytes(b"")
        self.assertIn("events.jsonl", self.online(DAYS[0], 1))

    def test_branch_ahead_checks_published_and_added_events_for_earlier_target(self):
        self.add(DAYS[0], True)
        self.add(DAYS[1], True)
        events = self.history / "events.jsonl"
        published = events.read_bytes()
        self.last = H.commit(
            str(self.history), DAYS[2], "1.1", {}, [{"date": DAYS[2], "server": s} for s in ("b", "c")], self.last
        )
        H.commit(str(self.history), "2026-12-20", "1.1", {}, [], self.last)
        raw = events.read_bytes()
        self.assertIn("发布尚未同步，分支已到 2026-12-20", self.online(DAYS[0]))
        for changed in (
            published,
            raw.replace(b'"a"', b'"x"'),
            raw.replace(b'"b"', b'"x"'),
            raw.rstrip(),
            raw + b"{}\n",
        ):
            with self.subTest(changed=changed):
                events.write_bytes(changed)
                self.assertIn("events.jsonl", self.online(DAYS[0], 1))
        events.unlink()
        self.assertIn("events.jsonl", self.online(DAYS[0], 1))

    def test_branch_ahead_short_events_response_is_inconclusive(self):
        self.add(DAYS[0], True)
        H.commit(str(self.history), DAYS[1], "1.1", {}, [{"date": DAYS[1]}], self.last)
        remote = self.remote

        def short_response(request, timeout):
            if request == V.DATA + "mcp-data/history/events.jsonl":
                source = io.BytesIO(b"")
                source.length = 10
                return source
            return remote(request, timeout)

        with patch.object(self, "remote", side_effect=short_response):
            self.assertIn("IncompleteRead", self.online(DAYS[0], 2))

    def test_branch_advances_during_download_or_only_events_change(self):
        self.add(DAYS[0], True)
        events = self.history / "events.jsonl"
        saved = events.read_bytes()
        events.write_bytes(saved + b"x")
        self.assertIn("events.jsonl", self.online(DAYS[0], 1))
        events.write_bytes(saved)
        remote = self.remote

        def advance(request, timeout):
            if request == V.DATA + "mcp-data/history/events.jsonl" and self.last["date"] == DAYS[0]:
                self.last = H.commit(str(self.history), DAYS[1], "1.1", {}, [{"date": DAYS[1]}], self.last)
            return remote(request, timeout)

        with patch.object(self, "remote", side_effect=advance):
            self.assertIn("发布尚未同步", self.online(DAYS[0]))

    def test_branch_advances_twice_during_event_download(self):
        self.add(DAYS[0], True)
        remote = self.remote
        base = V.DATA + "mcp-data/history/"

        def advance(request, timeout):
            if request == base + "events.jsonl" and self.last["date"] == DAYS[0]:
                self.last = H.commit(str(self.history), DAYS[1], "1.1", {}, [{"date": DAYS[1]}], self.last)
            elif request == base + "manifest.jsonl" and self.last["date"] == DAYS[1]:
                self.last = H.commit(str(self.history), DAYS[2], "1.1", {}, [{"date": DAYS[2]}], self.last)
            return remote(request, timeout)

        with patch.object(self, "remote", side_effect=advance):
            self.assertIn("发布尚未同步，分支已到 " + DAYS[2], self.online(DAYS[0]))

    def test_branch_keeps_advancing_is_inconclusive(self):
        self.add(DAYS[0], True)
        remote = self.remote
        days = iter(["2026-12-18", "2026-12-19", "2026-12-20"])

        def advance(request, timeout):
            if request == V.DATA + "mcp-data/history/events.jsonl":
                day = next(days)
                self.last = H.commit(str(self.history), day, "1.1", {}, [{"date": day}], self.last)
            return remote(request, timeout)

        with patch.object(self, "remote", side_effect=advance):
            self.online(DAYS[0], 2)
        self.assertEqual(self.last["date"], "2026-12-20")

    def test_branch_advancing_during_latest_download_cannot_hide_truncation(self):
        self.add(DAYS[0], True)
        remote = self.remote

        def advance(request, timeout):
            if request == V.DATA + "mcp-data/history/latest.json.gz":
                H.commit(str(self.history), DAYS[1], "1.1", {}, [{"date": DAYS[1]}], self.last)
                (self.history / "events.jsonl").write_bytes(b"")
            return remote(request, timeout)

        with patch.object(self, "remote", side_effect=advance):
            self.assertIn("events.jsonl", self.online(DAYS[0], 1))

    def test_rules_and_repeated_run_must_match_history(self):
        path = self.add(DAYS[0])
        raw = path.read_bytes()
        changed = raw.replace(b"1.1", b"2.1")
        path.write_bytes(changed)
        self.index.write_bytes(changed)
        self.assertIn("规则不符", self.check(path, 1))
        path.write_bytes(raw)
        self.index.write_bytes(raw)
        (self.history / "events.jsonl").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "already archived"):
            A.append(self.root, REV)
        self.assertEqual(path.read_bytes(), raw)

    def test_signing_wrong_key_changed_bytes_and_missing_signature(self):
        day = DAYS[0]
        path = self.add(day, True)
        key = self.archive / V.PUBLIC
        sig = path.with_suffix(".json.sig")
        self.assertIn("签名有效", self.check(day, 0, "--key", str(key)))
        self.assertNotIn(self.secret.encode(), b"".join(p.read_bytes() for p in self.archive.iterdir()))
        original = key.read_bytes()
        key.write_bytes(base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes_raw()))
        self.assertIn("公钥", self.check(day, 1))
        key.write_bytes(original)
        raw = path.read_bytes()
        changed = raw.replace(b"1.1", b"1.2")
        path.write_bytes(changed)
        self.index.write_bytes(changed)
        self.assertIn("签名", self.check(day, 1))
        self.index.write_bytes(raw)
        path.write_bytes(raw)
        sig.write_bytes(sig.read_bytes()[:-1] + bytes([sig.read_bytes()[-1] ^ 1]))
        self.check(day, 1)
        sig.unlink()
        self.check(day, 1)

    def test_standalone_download_and_historical_files(self):
        first = self.add(DAYS[0], True)
        saved = self.root / "saved.json"
        saved.write_bytes(first.read_bytes())
        old = self.versions[REV]
        self.add(DAYS[1])
        with patch.object(V, "urlopen", side_effect=self.remote):
            self.assertIn("签名有效", V.verify(str(saved)))
            self.assertIn("未签名", V.verify(DAYS[1]))
            saved.write_bytes(saved.read_bytes().replace(b"1.1", b"1.2"))
            with self.assertRaises(ValueError):
                V.verify(str(saved))
            old["events.jsonl"] += b"x"
            with self.assertRaisesRegex(ValueError, "events"):
                V.verify(DAYS[0])
        old["events.jsonl"] = old["events.jsonl"][:-1]

        def show(args, **kwargs):
            return subprocess.CompletedProcess(args, 0, stdout=old[args[-1].split(":history/")[1]])

        with patch.object(subprocess, "run", side_effect=show):
            self.check(first)

    def test_missing_public_record_and_network_failure(self):
        with patch.object(V, "urlopen", side_effect=HTTPError(V.ARCHIVE, 404, "missing", {}, None)):
            with self.assertRaisesRegex(ValueError, "缺少文件"):
                V.verify(DAYS[0])
        with patch.object(V, "urlopen", side_effect=HTTPError(V.ARCHIVE, 503, "offline", {}, None)):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(V.main([DAYS[0]]), 2)

    def test_connection_reset_and_incomplete_read_are_inconclusive(self):
        self.add(DAYS[0], True)
        remote = self.remote
        for url in (V.ARCHIVE + "chain.jsonl", V.DATA + "mcp-data/history/manifest.jsonl"):
            for error in (ConnectionResetError("reset"), IncompleteRead(b"partial", 123)):
                with self.subTest(url=url, error=type(error).__name__):

                    class Interrupted(io.BytesIO):
                        def read(self):
                            raise error

                    def interrupt(request, timeout):
                        return Interrupted() if request == url else remote(request, timeout)

                    with patch.object(self, "remote", side_effect=interrupt):
                        self.assertNotIn("MISMATCH", self.online(DAYS[0], 2))

    def test_short_snapshot_response_is_inconclusive(self):
        self.add(DAYS[0])
        remote = self.remote

        def short_response(request, timeout):
            if "/snapshots/" in request:
                source = io.BytesIO(b"partial")
                source.length = 10
                return source
            return remote(request, timeout)

        with patch.object(self, "remote", side_effect=short_response):
            self.assertIn("IncompleteRead", self.online(DAYS[0], 2))

    def test_permission_denied_is_inconclusive_but_missing_or_invalid_is_not(self):
        path = self.add(DAYS[0], True)
        sig = path.with_suffix(".json.sig")
        original = Path.read_bytes

        def denied(p):
            if p == sig:
                raise PermissionError("no access")
            return original(p)

        with patch.object(Path, "read_bytes", denied):
            self.assertIn("no access", self.check(path, 2))
        sig.write_bytes(b"bad")
        self.assertIn("签名或公钥不符", self.check(path, 1))
        sig.unlink()
        self.assertIn(sig.name, self.check(path, 1))

    def test_exercise_stamping_does_not_revisit_earlier_days(self):
        self.add(DAYS[0], True)
        latest = self.add(DAYS[1], True)
        with patch.object(A, "try_timestamp") as stamp:
            A.timestamps(self.archive, head_only=True)
        self.assertEqual([c.args[0] for c in stamp.call_args_list], [latest])
        self.assertFalse((self.archive / "timestamp-cursor.txt").exists())

    def test_timeouts_rotate_history_and_reserve_each_new_day(self):
        oldest = self.add("2026-12-01")
        for n in range(2, 8):
            self.add(f"2026-12-{n:02}")

        now = 0
        calls = []

        def timeout(manifest, deadline):
            nonlocal now
            calls.append(manifest.name)
            now += min(35, deadline - now)

        for n in range(8, 12):
            newest = self.add(f"2026-12-{n:02}")
            start, offset = now, len(calls)
            with (
                patch.object(A.time, "monotonic", side_effect=lambda: now),
                patch.object(A, "try_timestamp", side_effect=timeout),
            ):
                A.timestamps(self.archive)
            self.assertEqual(calls[offset], newest.name)
            self.assertGreater(len(calls) - offset, 1)
            self.assertLessEqual(now - start, 180)
            if n == 8:
                self.assertNotIn(oldest.name, calls)
            if n == 9:
                self.assertIn(oldest.name, calls)
        for n in range(2, 8):
            self.assertIn(f"2026-12-{n:02}.json", calls)
        A.publish(self.root, self.root / "site")
        self.assertFalse((self.root / "site/mcp/archive/timestamp-cursor.txt").exists())

    def test_legacy_proof_read_only_and_publish(self):
        path = self.add(DAYS[0], True)
        raw = path.read_bytes()
        proof = path.with_suffix(".json.ots")
        proof.write_bytes(receipt(raw))
        site = self.root / "_site"
        out = site / "mcp" / "archive"
        with (
            patch("daily_proofs.request", side_effect=TimeoutError),
            patch.object(subprocess, "run", side_effect=FileNotFoundError),
        ):
            A.timestamps(self.archive)
        self.assertEqual(proof.read_bytes(), receipt(raw))
        with patch.dict(sys.modules, {"opentimestamps.core.notary": None}):
            self.assertIn("时间尚未核实", self.check(path))
        with patch.object(subprocess, "run") as run:
            self.assertIn("时间已由", self.check(path, 0, "--time"))
            self.assertEqual(run.call_args.args[0][:2], ["ots", "verify"])
        with patch.object(subprocess, "run", side_effect=subprocess.CalledProcessError(1, "ots")):
            self.check(path, 2, "--time")
        with patch.object(subprocess, "run", side_effect=FileNotFoundError):
            self.check(path, 2, "--time")
        (self.archive / "junk.tmp").write_bytes(b"")
        A.publish(self.root, site)
        self.assertFalse((out / "junk.tmp").exists())
        for name in (V.PUBLIC, "chain.jsonl", path.name, proof.name, path.name + ".sig"):
            self.assertEqual((out / name).read_bytes(), (self.archive / name).read_bytes())
        self.assertEqual((out / "verify_daily.py").read_bytes(), (HERE / "verify_daily.py").read_bytes())
        self.assertIn("复制命令", (out / "index.html").read_text(encoding="utf-8"))
        for bad in (b"invalid", receipt(raw + b"x")):
            proof.write_bytes(bad)
            self.assertIn("时间证明无效", self.check(path, 1))

    def test_only_full_or_exercise_publish_gets_the_secret(self):
        workflow = (HERE.parent / ".github/workflows/mcp-score.yml").read_text(encoding="utf-8")
        self.assertEqual(workflow.count("secrets.SYNTHFIDE_SIGNING_KEY"), 1)
        steps = workflow.split("      - name: ")
        seal = next(s for s in steps if "secrets.SYNTHFIDE_SIGNING_KEY" in s)
        stamp = next(s for s in steps if "daily_archive.py timestamps" in s)
        self.assertIn("env.DRY != 'true' && (env.QUICK != 'true' || env.TRIALS_ONLY == 'true')", seal)
        self.assertIn("trials_only requires a signing key", seal)
        self.assertIn("continue-on-error: true", stamp)
        self.assertLess(workflow.index("history.py verify ledger/history"), workflow.index(seal))
        self.assertLess(workflow.index(seal), workflow.index(stamp))
        self.assertLess(workflow.index(stamp), workflow.index("git add archive"))
        self.assertIn("daily_archive.py publish ledger _site", workflow)

    def test_timestamp_failure_still_publishes_signed_record(self):
        workflow = (HERE.parent / ".github/workflows/mcp-score.yml").read_text(encoding="utf-8")
        steps = workflow.split("      - name: ")
        stamp = next(s for s in steps if "daily_archive.py timestamps" in s)
        self.assertIn("continue-on-error: true", stamp)
        for file in (HERE.parent / ".github/workflows").glob("*.yml"):
            self.assertNotIn("opentimestamps", file.read_text(encoding="utf-8").lower())
        self.assertIn("vars.SYNTHFIDE_TSA_URLS", stamp)
        self.assertRegex(stamp, r"(?m)^        timeout-minutes: [1-5]$")
        ledger = self.root / "ledger"
        (ledger / "history/snapshots").mkdir(parents=True)
        H.commit(str(ledger / "history"), DAYS[0], "1.1", {}, [], None)
        # Run the actual step bodies with offline package and Git substitutes.
        prelude = f"""
pip() {{ [[ "$*" != *opentimestamps* ]]; }}
git() {{
  case "$*" in
    *rev-parse*) echo {REV} ;;
    "add archive") test -f archive/{DAYS[0]}.json.sig ;;
    "diff --cached --quiet") return 0 ;;
    "push -q origin HEAD:mcp-data") echo published ;;
    *) return 99 ;;
  esac
}}
export -f git
python() {{ if [[ "$2" == timestamps ]]; then return 1; fi; {shlex.quote(Path(sys.executable).as_posix())} {shlex.quote(HERE.parent.as_posix())}/"$@"; }}
"""
        (self.root / "mcp-score").mkdir()
        (self.root / "mcp-score/push_ledger.sh").write_bytes(
            (HERE / "push_ledger.sh").read_bytes().replace(b"\r\n", b"\n")
        )
        env = dict(os.environ, SYNTHFIDE_SIGNING_KEY=self.secret, TRIALS_ONLY="false")

        def run(body):
            return subprocess.run(
                [shutil.which("bash") or "bash", "-ec", prelude + body],
                cwd=self.root,
                env=env,
                capture_output=True,
                text=True,
            )

        for marker in (
            "Install daily record dependencies",
            "daily_archive.py append",
            "daily_archive.py timestamps",
            "Publish history and archive together",
        ):
            step = next(s for s in steps if marker in s)
            body = step.split("        run: ", 1)[1]
            result = run(textwrap.dedent(body.removeprefix("|\n")))
            if step == stamp:
                self.assertEqual(result.returncode, 1, result.stderr)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("published", result.stdout)
        command = next(line.strip() for line in workflow.splitlines() if "daily_archive.py publish" in line)
        result = run(command)
        self.assertEqual(result.returncode, 0, result.stderr)
        dest = self.root / "_site/mcp/archive"
        self.assertTrue((dest / (DAYS[0] + ".json.sig")).is_file())
        self.assertIn("签名有效", V.verify(DAYS[0], ledger))
        # The site build discovers this module even when stamping was unavailable.
        (self.root / "opentimestamps.py").write_text("raise ImportError('unavailable')\n", encoding="utf-8")
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "unittest",
                "discover",
                "-s",
                str(HERE / "tests"),
                "-p",
                "test_daily_archive.py",
                "-k",
                "test_unsigned_repeat_exact_bytes",
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ran 1 test", result.stderr)
