"""Servers listed in other directories (sources.py) and how they are scanned, scored and shown."""

import io, json, os, subprocess, sys, tarfile, tempfile, time, unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import sources as X  # noqa: E402
import directory_snapshot as DS  # noqa: E402
import scan as SC  # noqa: E402
import score as S  # noqa: E402
import lookup as L  # noqa: E402
import claims as C  # noqa: E402
import build  # noqa: E402
import report as RP  # noqa: E402

NOW = datetime(2026, 12, 18, tzinfo=timezone.utc)


def reg_entry(name, repo, sub=None):
    r = {"url": repo, "source": "github"}
    if sub:
        r["subfolder"] = sub
    return {
        "server": {"name": name, "description": "d", "version": "1.0.0", "repository": r},
        "_meta": {
            "io.modelcontextprotocol.registry/official": {"status": "active", "updatedAt": "2026-12-01T00:00:00Z"}
        },
    }


def write(d, name, data):
    with open(os.path.join(d, name), "w") as f:
        json.dump(data, f)


class Snapshot(unittest.TestCase):
    def prepared_snapshot(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        repo = "https://github.com/alice/tool"
        write(root, "lists.json", {"lists": {k: [[repo, "new"]] for k in X.SOURCES if k != "mcp.so"}})
        write(root, "mcpso.json", {"pages": {"https://mcp.so/servers/example": {"repo": repo}}})
        archive = root / "snapshot.gz"
        DS.pack(root, archive)
        return root / "live", archive

    def test_existing_backup_is_untouched_with_missing_empty_or_populated_destination(self):
        for state in ("missing", "empty", "populated"):
            with self.subTest(state=state):
                dest, archive = self.prepared_snapshot()
                backup = dest.with_name("live.previous")
                backup.mkdir()
                for name in DS.FILES:
                    (backup / name).write_bytes(name.encode())
                before = backup.stat()
                if state != "missing":
                    dest.mkdir()
                if state == "populated":
                    (dest / DS.FILES[0]).write_bytes(b"live")
                DS.unpack(dest, archive)
                self.assertEqual(X.external_entries([], dest), X.external_entries([], dest.parent))
                self.assertTrue(os.path.samestat(before, backup.stat()))
                self.assertEqual({p.name: p.read_bytes() for p in backup.iterdir()}, {n: n.encode() for n in DS.FILES})

    def test_restart_checks_installed_files_before_resuming_cleanup(self):
        for removed in (0, 1):
            with self.subTest(removed=removed):
                dest, archive = self.prepared_snapshot()
                dest.mkdir()
                for name in DS.FILES:
                    (dest / name).write_bytes(b"original")
                unlink = Path.unlink

                def interrupt(path, *args, **kwargs):
                    if path.name == DS.FILES[removed] and path.parent != dest:
                        raise OSError("cleanup interrupted")
                    unlink(path, *args, **kwargs)

                with patch.object(Path, "unlink", interrupt), self.assertRaisesRegex(OSError, "cleanup interrupted"):
                    DS.unpack(dest, archive)
                installed = dest.stat()
                DS.unpack(dest, archive)
                self.assertTrue(os.path.samestat(installed, dest.stat()))
                self.assertEqual(X.external_entries([], dest), X.external_entries([], dest.parent))
                self.assertEqual(
                    {p.name for p in dest.parent.iterdir()}, {*DS.FILES, "live", "snapshot.gz", ".live.restore.lock"}
                )

    def test_second_process_cannot_resume_during_install_or_rollback(self):
        dest, archive = self.prepared_snapshot()
        dest.mkdir()
        for name in DS.FILES:
            (dest / name).write_bytes(b"original")
        transaction = dest.parent / ".live.restore"
        old = transaction / "previous"
        contender = """
import sys
from pathlib import Path
import directory_snapshot as ds
try:
    ds.unpack(*map(Path, sys.argv[1:]))
except BlockingIOError:
    sys.exit(73)
"""
        rename = Path.rename
        checkpoints = []

        def pause(path, target):
            if path in (dest, transaction / "ready", transaction):
                checkpoints.append(path.name)
                run = subprocess.run(
                    [sys.executable, "-B", "-c", contender, dest, archive], cwd=Path(HERE).parent, timeout=20
                )
                self.assertEqual(run.returncode, 73)
                original = old if path.name == "ready" else dest
                self.assertEqual([(original / name).read_bytes() for name in DS.FILES], [b"original"] * 2)
                if path.name == "ready":
                    raise OSError("install interrupted")
            return rename(path, target)

        with patch.object(Path, "rename", pause), self.assertRaisesRegex(OSError, "install interrupted"):
            DS.unpack(dest, archive)
        self.assertEqual(checkpoints, ["live", "ready", ".live.restore"])
        self.assertFalse(transaction.exists())
        self.assertEqual([(dest / name).read_bytes() for name in DS.FILES], [b"original"] * 2)
        DS.unpack(dest, archive)
        self.assertEqual(X.external_entries([], dest), X.external_entries([], dest.parent))

    def test_process_exit_before_installed_files_are_checked(self):
        dest, archive = self.prepared_snapshot()
        dest.mkdir()
        for name in DS.FILES:
            (dest / name).write_bytes(b"original")
        stop = """
import os, sys
from pathlib import Path
import directory_snapshot as ds
dest, archive = map(Path, sys.argv[1:])
check = ds.check_files
def interrupted(folder, doc):
    if folder == dest:
        os._exit(71)
    check(folder, doc)
ds.check_files = interrupted
ds.unpack(dest, archive)
"""
        run = subprocess.run([sys.executable, "-B", "-c", stop, dest, archive], cwd=Path(HERE).parent)
        self.assertEqual(run.returncode, 71)
        old = dest.parent / ".live.restore/previous"
        current = dest / "mcpso.json"
        actual = current.read_bytes()
        current.write_bytes(b"{}")
        with self.assertRaises(ValueError):
            DS.unpack(dest, archive)
        self.assertEqual([(old / name).read_bytes() for name in DS.FILES], [b"original"] * 2)
        current.write_bytes(actual)
        (old / "lists.json").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            DS.unpack(dest, archive)
        self.assertEqual((old / "lists.json").read_bytes(), b"changed")
        (old / "lists.json").write_bytes(b"original")
        DS.unpack(dest, archive)
        self.assertFalse(old.parent.exists())
        self.assertEqual(X.external_entries([], dest), X.external_entries([], dest.parent))

    def test_unknown_restore_directory_is_left_alone(self):
        dest, archive = self.prepared_snapshot()
        old = dest.parent / ".live.restore/previous"
        old.mkdir(parents=True)
        (old / "lists.json").write_bytes(b"saved")
        with self.assertRaises(FileExistsError):
            DS.unpack(dest, archive)
        self.assertFalse(dest.exists())
        self.assertEqual((old / "lists.json").read_bytes(), b"saved")

    def test_retry_can_finish_an_earlier_install_before_using_a_new_snapshot(self):
        dest, archive = self.prepared_snapshot()
        dest.mkdir()
        (dest / "lists.json").write_bytes(b"original")
        rename = Path.rename

        def interrupt(path, target):
            if path.name == ".live.restore":
                raise OSError("stopped before removing the restore record")
            return rename(path, target)

        with patch.object(Path, "rename", interrupt), self.assertRaises(OSError):
            DS.unpack(dest, archive)
        self.assertEqual({p.name for p in (dest.parent / ".live.restore").iterdir()}, {"state.json"})
        pages = json.loads((dest.parent / "mcpso.json").read_bytes())
        write(dest.parent, "mcpso.json", dict(pages, pending=17))
        DS.pack(dest.parent, archive)
        DS.unpack(dest, archive)
        self.assertEqual(json.loads((dest / "mcpso.json").read_bytes())["pending"], 17)
        self.assertFalse((dest.parent / ".live.restore").exists())

    def test_round_trip_and_reject_incomplete_snapshot_before_install(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            dest, path = folder / "dest", folder / "snapshot.gz"
            repo = "https://github.com/alice/tool"
            lists = {key: [[repo, "demo"]] for key in X.SOURCES if key != "mcp.so"}
            write(folder, "lists.json", {"lists": lists})
            write(
                folder,
                "mcpso.json",
                {
                    "pages": {"https://mcp.so/servers/example": {"repo": repo}},
                    "synced_at": "2026-12-15T02:00:00Z",
                    "pending": 9,
                },
            )
            DS.pack(folder, path)
            with patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(folder / "summary")):
                DS.unpack(dest, path)
            self.assertIn("2026-12-15T02:00:00Z", (folder / "summary").read_text())
            self.assertIn("pending 9", (folder / "summary").read_text())
            self.assertEqual(X.external_entries([], folder), X.external_entries([], dest))
            lists.pop("docker-mcp-registry")
            write(folder, "lists.json", {"lists": lists})
            with self.assertRaises(ValueError):
                DS.pack(folder, path)
            path.write_bytes(b"truncated")
            with self.assertRaises(OSError):
                DS.unpack(dest, path)
            self.assertEqual(len(X.external_entries([], dest)), 1)

    def test_partial_write_never_replaces_a_directory_and_bad_limits_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            target, archive = folder / "live", folder / "new.gz"
            target.mkdir()
            for name in DS.FILES:
                (target / name).write_bytes(b"previous")
            repo = "https://github.com/alice/tool"
            write(folder, "lists.json", {"lists": {k: [[repo, "new"]] for k in X.SOURCES if k != "mcp.so"}})
            state = {"day": "2026-12-18", "spent_s": 90, "stopped": True}
            pages = {"https://mcp.so/servers/example": {"repo": repo}}
            for bad in ({"day": "2026-02-31"}, {"spent_s": -1}, {"spent_s": float("nan")}, {"stopped": 1}):
                write(folder, "mcpso.json", {"today": state | bad, "pages": pages})
                with self.assertRaises(ValueError):
                    DS.pack(folder, archive)
            write(folder, "mcpso.json", {"today": state, "pages": pages})
            DS.pack(folder, archive)
            real = SC._save

            def fail_second(data, path):
                if path.endswith("mcpso.json"):
                    raise OSError("write interrupted")
                real(data, path)

            with patch.object(SC, "_save", side_effect=fail_second), self.assertRaises(OSError):
                DS.unpack(target, archive)
            self.assertEqual([(target / name).read_bytes() for name in DS.FILES], [b"previous"] * 2)
            DS.unpack(target, archive)
            self.assertEqual(json.loads((target / "mcpso.json").read_bytes())["today"], state)

    def test_directory_recovery_survives_two_rename_failures_and_rejects_unmanaged_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            dest, archive = root / "live", root / "snapshot.gz"
            dest.mkdir()
            repo = "https://github.com/alice/tool"
            write(root, "lists.json", {"lists": {k: [[repo, "new"]] for k in X.SOURCES if k != "mcp.so"}})
            write(root, "mcpso.json", {"pages": {"https://mcp.so/servers/example": {"repo": repo}}})
            DS.pack(root, archive)
            for name in DS.FILES:
                (dest / name).write_bytes(b"previous")
            other = dest / "local.txt"
            other.write_bytes(b"local")
            with self.assertRaisesRegex(ValueError, "only"):
                DS.unpack(dest, archive)
            self.assertEqual(other.read_bytes(), b"local")
            other.unlink()
            rename = Path.rename

            def unavailable(path, target):
                if target == dest:
                    raise OSError("target unavailable")
                return rename(path, target)

            with patch.object(Path, "rename", unavailable), self.assertRaises(OSError):
                DS.unpack(dest, archive)
            old = root / ".live.restore/previous"
            self.assertFalse(dest.exists())
            self.assertEqual([(old / n).read_bytes() for n in DS.FILES], [b"previous"] * 2)
            dest.mkdir()
            check = DS.check_files

            def corrupt(folder, doc):
                if folder == dest:
                    (folder / DS.FILES[0]).write_bytes(b"{}")
                check(folder, doc)

            with patch.object(DS, "check_files", side_effect=corrupt), self.assertRaises(ValueError):
                DS.unpack(dest, archive)
            self.assertEqual([(dest / n).read_bytes() for n in DS.FILES], [b"previous"] * 2)
            DS.unpack(dest, archive)
            self.assertFalse(old.exists())
            self.assertEqual(X.external_entries([], root), X.external_entries([], dest))

    def test_late_reservation_stops_at_midnight(self):
        clock = [datetime.fromisoformat("2026-12-19T23:59:59Z").timestamp()]
        calls = []
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, DIRECTORY_DAY="2026-12-19"):
            X.fetch_mcpso(
                os.path.join(d, "m.json"),
                now="2026-12-19T23:59:59Z",
                clock=lambda: clock[0],
                sleep=lambda s: clock.__setitem__(0, clock[0] + s),
                sitemap=lambda *_: {"https://mcp.so/servers/example": "1"},
                page=lambda u, *_: calls.append(u),
            )
            self.assertEqual(calls, [])


class ParseRepo(unittest.TestCase):
    def test_repository_root(self):
        self.assertEqual(X.parse_repo("https://github.com/Alice/Tool"), ("Alice", "Tool", ""))
        self.assertEqual(X.parse_repo("https://github.com/alice/tool.git/"), ("alice", "tool", ""))

    def test_a_folder_of_a_repository_is_a_subpath(self):
        self.assertEqual(X.parse_repo("https://github.com/a/mono/tree/main/servers/x"), ("a", "mono", "servers/x"))

    def test_only_a_whole_plain_address_names_a_repository(self):
        # a browser resolves each of these to alice/other, never to bob/thing
        for u in (
            "https://github.com/bob/thing%20/../../alice/other",
            "https://github.com/bob/thing/../../alice/other",
            "https://github.com/bob/thing/..\\..\\alice/other",
            "https://github.com/bob/thing /../../alice/other",
            "https://github.com/bob/thing\t/../../alice/other",
            "https://github.com/bob/thing/tree/main/../../../alice/other",
            "https://github.com/bob/thing%2F..%2F..%2Falice%2Fother",
            'https://github.com/bob/thing"/../x',
        ):
            self.assertIsNone(X.parse_repo(u), u)
        self.assertEqual(X.parse_repo("https://github.com/bob/thing#readme"), ("bob", "thing", ""))
        self.assertEqual(X.parse_repo("https://github.com/bob/thing?tab=readme"), ("bob", "thing", ""))

    def test_pages_that_are_not_a_repository(self):
        for u in (
            "https://github.com/a/b/issues/3",
            "https://github.com/orgs/acme",
            "https://github.com/topics/mcp",
            "https://github.com/punkpeye/awesome-mcp-servers",
            "https://github.com/chatmcp/mcp-directory",
            "https://gitlab.com/a/b",
            "not a url",
        ):
            self.assertIsNone(X.parse_repo(u), u)


class Lists(unittest.TestCase):
    MD = "\n".join(
        [
            "# Awesome",
            "- [Self](https://github.com/punkpeye/awesome-mcp-servers) - the list",
            "- [alice/tool](https://github.com/alice/tool) 🐍 ☁️ - Reads **files** and [docs](https://x.y).",
            "* [bob/thing](https://github.com/bob/thing) ![badge](https://img/x.svg) — Does things",
            "- [site](https://example.com/x) - not GitHub",
            "Some text https://github.com/carol/c not an item",
        ]
    )

    def test_items_and_descriptions(self):
        items = X.parse_list(self.MD)
        self.assertEqual(
            [u for u, _ in items],
            [
                "https://github.com/punkpeye/awesome-mcp-servers",
                "https://github.com/alice/tool",
                "https://github.com/bob/thing",
            ],
        )
        self.assertEqual(items[1][1], "Reads files and docs.")
        self.assertEqual(items[2][1], "Does things")

    def test_a_list_that_shrinks_by_more_than_half_keeps_the_last_copy(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "lists.json")
            big = "\n".join(f"- [r{i}](https://github.com/o/r{i}) - x" for i in range(10)).encode()
            small = b"- [r0](https://github.com/o/r0) - x"
            X.fetch_lists(p, get=lambda u: (200, big) if "awesome" in u else (0, b""), now="T1")
            X.fetch_lists(p, get=lambda u: (200, small) if "awesome" in u else (0, b""), now="T2")
            doc = json.load(open(p))
            self.assertEqual(len(doc["lists"]["awesome-mcp-servers"]), 10)
            self.assertEqual(doc["synced_at"]["awesome-mcp-servers"], "T1")  # the failed read does not count as a sync

    # a list whose links all point to one repository is not accepted
    def test_a_list_pointing_everything_at_one_repository_keeps_the_last_copy(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "lists.json")
            good = "\n".join(f"- [r{i}](https://github.com/o/r{i}) - x" for i in range(10)).encode()
            same = "\n".join(f"- [r{i}](https://github.com/o/same) - x" for i in range(10)).encode()
            X.fetch_lists(p, get=lambda u: (200, good) if "punkpeye" in u else (0, b""), now="T1")
            X.fetch_lists(p, get=lambda u: (200, same) if "punkpeye" in u else (0, b""), now="T2")
            self.assertEqual(X._distinct(json.load(open(p))["lists"]["awesome-mcp-servers"]), 10)

    def test_docker_registry_archive(self):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            for name, y in (
                (
                    "notion",
                    "name: notion\nsource:\n  project: https://github.com/makenotion/notion-mcp-server\n  commit: abc\n",
                ),
                (
                    "stripe",
                    "name: stripe\nsource:\n  project: https://github.com/stripe/agent-toolkit\n  directory: tools/mcp\n",
                ),
                ("none", "name: none\nabout:\n  title: x\n"),
            ):
                data = y.encode()
                info = tarfile.TarInfo(f"mcp-registry-main/servers/{name}/server.yaml")
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
        got = dict((d, u) for u, d in X.parse_docker(buf.getvalue()))
        self.assertEqual(got["notion"], "https://github.com/makenotion/notion-mcp-server")
        self.assertEqual(X.parse_repo(got["stripe"])[2], "tools/mcp")  # a monorepo package: left out by the merge
        self.assertNotIn("none", got)


class McpSo(unittest.TestCase):
    def run_fetch(self, p, sm, pages, now="2026-12-18T00:00:00Z", **kw):
        seen = []

        def page(u, *_):
            seen.append(u)
            return pages.get(u, {"repo": None})

        X.fetch_mcpso(p, sitemap=lambda *_: sm, page=page, sleep=lambda s: None, now=now, **kw)
        return seen

    def test_reads_only_new_or_changed_pages(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "mcpso.json")
            a, b = "https://mcp.so/servers/a", "https://mcp.so/servers/b"
            self.run_fetch(p, {a: "1", b: "1"}, {a: {"repo": "https://github.com/o/a"}})
            seen = self.run_fetch(
                p, {a: "1", b: "2"}, {b: {"repo": "https://github.com/o/b"}}, now="2026-12-19T00:00:00Z"
            )
            self.assertEqual(seen, [b])
            self.assertEqual(json.load(open(p))["pages"][b]["repo"], "https://github.com/o/b")

    def test_stops_for_the_day_when_the_site_asks(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "mcpso.json")
            sm = {f"https://mcp.so/servers/{i}": "1" for i in range(5)}
            seen = []

            def page(u, *_):
                seen.append(u)
                return X.STOP

            X.fetch_mcpso(p, sitemap=lambda *_: sm, page=page, sleep=lambda s: None, now="2026-12-18T00:00:00Z")
            self.assertEqual(len(seen), 1)

    def test_unreadable_or_much_shorter_sitemap_keeps_the_last_list(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "mcpso.json")
            sm = {f"https://mcp.so/servers/{i}": "1" for i in range(10)}
            self.run_fetch(p, sm, {})
            before = json.load(open(p))["pages"]
            X.fetch_mcpso(p, sitemap=lambda *_: None, page=lambda u, *_: None, sleep=lambda s: None, now="T")
            X.fetch_mcpso(
                p, sitemap=lambda *_: dict(list(sm.items())[:3]), page=lambda u, *_: None, sleep=lambda s: None, now="T"
            )
            self.assertEqual(json.load(open(p))["pages"], before)

    # a 403 or 429 stops reading for the rest of the day, also in a second run
    def test_a_stop_holds_for_the_rest_of_the_day(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "mcpso.json")
            sm = {f"https://mcp.so/servers/{i}": "1" for i in range(5)}
            calls = []
            X.fetch_mcpso(
                p,
                sitemap=lambda *_: X.STOP,
                page=lambda u, *_: calls.append(u),
                sleep=lambda s: None,
                now="2026-12-18T03:00:00Z",
            )
            X.fetch_mcpso(
                p,
                sitemap=lambda *_: sm,
                page=lambda u, *_: calls.append(u),
                sleep=lambda s: None,
                now="2026-12-18T09:00:00Z",
            )
            self.assertEqual(calls, [])
            X.fetch_mcpso(
                p,
                sitemap=lambda *_: sm,
                page=lambda u, *_: calls.append(u) or {"repo": None},
                sleep=lambda s: None,
                now="2026-12-19T03:00:00Z",
            )
            self.assertEqual(len(calls), 5)  # the next day reads again

    # the budget is per day and counts every run of that day
    def test_the_budget_is_shared_by_every_run_of_the_day(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "mcpso.json")
            sm = {f"https://mcp.so/servers/{i}": "1" for i in range(100)}
            t = [0.0]

            def page(u, *_):
                t[0] += 10
                return {"repo": "https://github.com/o/" + u[-2:].strip("/")}

            kw = dict(sitemap=lambda *_: sm, page=page, sleep=lambda s: None, clock=lambda: t[0], budget_s=100)
            a, _ = X.fetch_mcpso(p, now="2026-12-18T03:00:00Z", **kw)
            b, _ = X.fetch_mcpso(p, now="2026-12-18T05:00:00Z", **kw)
            self.assertEqual((a, b), (10, 0))

    # a redesign that hides repoUrl must not empty the list
    def test_a_page_change_that_hides_every_repository_keeps_the_last_list(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "mcpso.json")
            sm = {f"https://mcp.so/servers/{i}": "1" for i in range(10)}
            self.run_fetch(p, sm, {u: {"repo": "https://github.com/o/r" + u[-1]} for u in sm})
            sm2 = {u: "2" for u in sm}
            X.fetch_mcpso(
                p,
                sitemap=lambda *_: sm2,
                page=lambda u, *_: {"repo": None},
                sleep=lambda s: None,
                now="2026-12-20T00:00:00Z",
            )
            self.assertEqual(sum(1 for v in json.load(open(p))["pages"].values() if v["repo"]), 10)

    # every page pointing at one address counts as one repository
    def test_a_redesign_that_points_every_page_at_one_address_keeps_the_last_list(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "mcpso.json")
            sm = {f"https://mcp.so/servers/{i}": "1" for i in range(10)}
            self.run_fetch(p, sm, {u: {"repo": "https://github.com/o/r" + u[-1]} for u in sm})
            X.fetch_mcpso(
                p,
                sitemap=lambda *_: {u: "2" for u in sm},
                page=lambda u, *_: {"repo": "https://github.com/chatmcp/x"},
                sleep=lambda s: None,
                now="2026-12-20T00:00:00Z",
            )
            self.assertEqual(X._repos(json.load(open(p))["pages"]), 10)

    def test_synced_only_when_every_page_has_been_read(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "mcpso.json")
            sm = {f"https://mcp.so/servers/{i}": "1" for i in range(5)}
            t = [0.0]

            def page(u, *_):
                t[0] += 10
                return {"repo": None}

            X.fetch_mcpso(
                p,
                sitemap=lambda *_: sm,
                page=page,
                sleep=lambda s: None,
                clock=lambda: t[0],
                budget_s=20,
                now="2026-12-18T00:00:00Z",
            )
            self.assertIsNone(json.load(open(p))["synced_at"])
            X.fetch_mcpso(
                p,
                sitemap=lambda *_: sm,
                page=page,
                sleep=lambda s: None,
                clock=lambda: t[0],
                budget_s=100,
                now="2026-12-19T00:00:00Z",
            )
            self.assertEqual(json.load(open(p))["synced_at"], "2026-12-19T00:00:00Z")

    def test_removed_pages_leave_the_list(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "mcpso.json")
            a, b = "https://mcp.so/servers/a", "https://mcp.so/servers/b"
            c = "https://mcp.so/servers/c"
            self.run_fetch(p, {a: "1", b: "1", c: "1"}, {})
            self.run_fetch(
                p, {a: "2", c: "1"}, {a: {"gone": True}}, now="2026-12-19T00:00:00Z"
            )  # b left the sitemap; a answers 404
            self.assertEqual(list(json.load(open(p))["pages"]), [c])

    # a slow page ends the day's reading, so two requests never overlap, and the
    # sitemap gets no more time than the day has left
    def test_a_slow_page_ends_the_days_reading(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "mcpso.json")
            sm = {f"https://mcp.so/servers/{i}": "1" for i in range(5)}
            calls = []

            def page(u, *_):
                calls.append(u)
                time.sleep(3)
                return {"repo": None}

            X.fetch_mcpso(
                p, sitemap=lambda *_: sm, page=page, sleep=lambda s: None, budget_s=1, now="2026-12-18T00:00:00Z"
            )
            self.assertEqual(len(calls), 1)
            calls.clear()
            t = time.time()

            def slow_sitemap(*_):
                time.sleep(3)
                return sm

            X.fetch_mcpso(
                os.path.join(d, "b.json"),
                sitemap=slow_sitemap,
                page=page,
                sleep=lambda s: None,
                budget_s=1,
                now="2026-12-18T00:00:00Z",
            )
            self.assertLess(time.time() - t, 2.5)
            self.assertEqual(calls, [])

    def test_a_timed_out_request_stops_the_rest_of_the_day_even_with_budget_left(self):
        orig = X._within

        def short(fn, arg, secs):
            return orig(fn, arg, min(secs, 0.3))

        X._within = short
        try:
            with tempfile.TemporaryDirectory() as d:
                sm = {f"https://mcp.so/servers/{i}": "1" for i in range(5)}
                calls = []

                def page(u, *_):
                    calls.append(u)
                    time.sleep(1)
                    return {"repo": None}

                def slow_sitemap(*_):
                    calls.append("sitemap")
                    time.sleep(1)
                    return sm

                for name, smap in (("a.json", lambda *_: sm), ("b.json", slow_sitemap)):
                    p = os.path.join(d, name)
                    X.fetch_mcpso(
                        p, sitemap=smap, page=page, sleep=lambda s: None, budget_s=3600, now="2026-12-18T01:00:00Z"
                    )
                    n = len(calls)
                    self.assertTrue(json.load(open(p))["today"]["stopped"])
                    X.fetch_mcpso(
                        p, sitemap=smap, page=page, sleep=lambda s: None, budget_s=3600, now="2026-12-18T05:00:00Z"
                    )
                    self.assertEqual(len(calls), n)  # same day: nothing more is requested
                    X.fetch_mcpso(
                        p,
                        sitemap=lambda *_: sm,
                        page=lambda u, *_: {"repo": None},
                        sleep=lambda s: None,
                        budget_s=3600,
                        now="2026-12-19T01:00:00Z",
                    )
                    self.assertFalse(json.load(open(p))["today"]["stopped"])  # next day reads again
        finally:
            X._within = orig

    # the pause between pages counts, so no request starts past the budget
    def test_no_request_starts_after_the_budget_is_used(self):
        with tempfile.TemporaryDirectory() as d:
            now = [0.0]
            calls = []

            def sleep(s):
                now[0] += s

            X.fetch_mcpso(
                os.path.join(d, "m.json"),
                budget_s=0.5,
                pause=1.0,
                sleep=sleep,
                clock=lambda: now[0],
                sitemap=lambda *_: {"https://mcp.so/servers/a": "1"},
                page=lambda u, *_: calls.append(u),
                now="2026-12-18T00:00:00Z",
            )
            self.assertEqual(calls, [])

    # the sitemap reader starts no request after its deadline
    def test_the_sitemap_starts_no_request_after_its_deadline(self):
        calls = []

        def http(u, **k):
            calls.append(u)
            return 200, b"<loc>https://mcp.so/sitemap.xml?section=servers&amp;page=1</loc>"

        orig = SC.http
        SC.http = http
        try:
            self.assertIsNone(X.mcpso_sitemap(time.time() + 0.3))
            self.assertEqual(len(calls), 1)  # the index only: its first part would start after the deadline
            self.assertIsNone(X.mcpso_sitemap(time.time() - 1))
            self.assertEqual(len(calls), 1)  # past the deadline: not even the index
        finally:
            SC.http = orig

    def test_the_sitemap_never_sends_us_to_another_site(self):
        calls, orig, wait = [], SC.http, time.sleep
        own = "https://mcp.so/sitemap.xml?section=servers&amp;page=1"

        def http(u, **k):
            calls.append(u)
            return 200, (
                f"<loc>https://other.example/sitemap?section=servers</loc><loc>http://mcp.so/a?section=servers</loc><loc>https://mcp.so@other.example/?section=servers</loc><loc>https://mcp.so:8443/?section=servers</loc><loc>https://mcp.so/other?section=servers</loc><loc>https://mcp.so/sitemap.xml?section=servers&amp;go=1</loc><loc>{own}#a</loc><loc>{own}</loc><loc>{own}</loc>"
                if len(calls) == 1
                else "<url><loc>https://mcp.so/servers/a</loc><lastmod>1</lastmod></url>"
            ).encode()

        SC.http, X.time.sleep = http, lambda s: None
        try:
            X.mcpso_sitemap()
        finally:
            SC.http, X.time.sleep = orig, wait
        self.assertEqual(calls, [X.MCPSO_SITEMAP, "https://mcp.so/sitemap.xml?section=servers&page=1"])

    def test_no_saved_state_allows_reading_after_the_site_asked_to_stop(self):
        now, saved, orig = [0.0], [], SC._save

        def page(u, *_):
            now[0] += 400  # long enough for a checkpoint
            return X.STOP

        SC._save = lambda doc, path: saved.append(json.loads(json.dumps(doc["today"])))
        try:
            with tempfile.TemporaryDirectory() as d:
                X.fetch_mcpso(
                    os.path.join(d, "m.json"),
                    sitemap=lambda *_: {"https://mcp.so/servers/a": "1"},
                    page=page,
                    clock=lambda: now[0],
                    sleep=lambda s: None,
                    budget_s=3600,
                    now="2026-12-18T00:00:00Z",
                )
        finally:
            SC._save = orig
        self.assertTrue(saved and all(t["stopped"] for t in saved), saved)

    def test_a_page_request_never_starts_after_its_deadline(self):
        calls = []
        orig = SC.http
        SC.http = lambda u, **k: calls.append(u) or (200, b"")
        try:
            self.assertIsNone(X.mcpso_page("https://mcp.so/servers/a", time.time() - 0.001))
            self.assertEqual(calls, [])
            self.assertIsNone(
                X.mcpso_page("https://mcp.so/servers/a", time.time() + 5)
            )  # no page data: read again later
            self.assertEqual(len(calls), 1)
        finally:
            SC.http = orig
        seen = []  # fetch_mcpso hands each page its own deadline
        with tempfile.TemporaryDirectory() as d:
            X.fetch_mcpso(
                os.path.join(d, "m.json"),
                sitemap=lambda *_: {"https://mcp.so/servers/a": "1"},
                page=lambda u, deadline: seen.append(deadline - time.time()) or {"repo": None},
                sleep=lambda s: None,
                budget_s=3600,
                now="2026-12-18T00:00:00Z",
            )
        self.assertTrue(0 < seen[0] <= 90, seen)
        # every deadline is capped by the day's end, set from the same reading of the clock as the start
        got, reads = [], []
        base = time.time()

        def clock():  # moves on by 1 ms at every reading, like a thread paused between two readings
            reads.append(base + 0.001 * len(reads))
            return reads[-1]

        with tempfile.TemporaryDirectory() as d:
            X.fetch_mcpso(
                os.path.join(d, "m.json"),
                sitemap=lambda dl: got.append(dl) or {"https://mcp.so/servers/a": "1"},
                page=lambda u, dl: got.append(dl) or {"repo": None},
                clock=clock,
                sleep=lambda s: None,
                budget_s=2,
                now="2026-12-18T00:00:00Z",
            )
        self.assertEqual(len(got), 2)
        self.assertTrue(all(dl <= reads[0] + 2 for dl in got), [dl - reads[0] for dl in got])

    def test_a_page_that_never_finishes_is_given_up(self):
        t = time.time()
        self.assertIsNone(X._within(lambda u: time.sleep(5), "u", 0.2))
        self.assertLess(time.time() - t, 2)
        self.assertEqual(X._within(lambda u: {"repo": u}, "x", 2), {"repo": "x"})

    def test_repo_field_of_the_pages_own_server(self):
        ROOT = '$R[12]={i:"__root__#",s:"success",l:$R[13]={colorMode:"x"}}'

        def S(code):
            return '<script data-tsr-stream-part="">' + code + "</script>"

        def state(*matches):
            return (
                "$R[0]={manifest:$R[1]={routes:{}},matches:$R[11]=["
                + ",".join((ROOT,) + matches)
                + '],lastMatchId:"x"}'
            )

        def data(*matches, tail=X.CALL, before="", one=False):
            code = before + X.ROUTER + state(*matches) + tail
            if one:  # the layout with everything in one script
                return S(X.TSR_BEFORE + code + X.TSR_AFTER)
            return "<!--$-->" + S(X.TSR_BEFORE[:-1]) + "<p>x</p>" + S(code) + S(X.TSR_AFTER[1:])

        def match(fields, slug="Alice-Server", extra="", i="alice-server"):
            return (
                '$R[25]={i:"#servers#$name#servers#' + i + '",u:1797573474662,s:"success",l:$R[26]={server:$R[27]='
                '{id:"iss_1_a",slug:"' + slug + '",previousSlug:null,name:"A",description:"x",'
                'lastCommitAt:$R[28]=new Date("2025-06-08T07:59:55.000Z"),rating:void 0,verified:!1,'
                + fields
                + "},"
                + extra
                + "related:$R[30]=[]}}"
            )

        def page(*a, **k):
            return data(match(*a, **k))

        real = 'iconUrl:"https://a/b.png",repoUrl:"https://github.com/alice/other",websiteUrl:""'
        alice = (True, "https://github.com/alice/other")
        self.assertEqual(X.page_repo(page(real), "alice-server"), alice)  # the sitemap's addresses are lower case
        self.assertEqual(X.page_repo(data(match(real), one=True), "alice-server"), alice)  # the other layout
        self.assertEqual(X.page_repo(page('note:"it\'s [x {",' + real), "alice-server"), alice)
        self.assertEqual(X.page_repo(page('"repoUrl" : "https://github.com/alice/other"'), "alice-server"), alice)
        self.assertEqual(
            X.page_repo(page('description:"İstanbul",' + real).replace('description:"x",', ""), "alice-server"), alice
        )  # lower() would turn İ into two characters
        self.assertEqual(X.page_repo(page(real).replace("</script>", "</SCRIPT>"), "alice-server"), alice)
        # comment marks inside the data's strings are text, not comments
        self.assertEqual(
            X.page_repo(page('note:"<!--",' + real, extra='other:{note:"-->",repoUrl:null},'), "alice-server"), alice
        )
        quoted = 'summary:"{\\"repoUrl\\":\\"https://github.com/bob/thing\\"} and ,repoUrl:\\"https://github.com/bob/thing\\""'
        bob = 'repoUrl:"https://github.com/bob/thing"'
        nested = '{i:"#servers#alice-server",u:1,s:"success",l:{server:{slug:"alice-server",' + bob + "}}}"
        router = X.ROUTER + "$R[0]={matches:[" + nested + "]}" + X.CALL
        # the page names no repository: read, nothing to add
        for body in (page("repoUrl:null," + quoted), page('repoUrl:""')):
            self.assertEqual(X.page_repo(body, "alice-server"), (True, None), body)
        # the page's data is not as expected: not read now, tried again another day
        three = data(match(real))
        for n, body in enumerate(
            (
                page(quoted),  # quoted examples only, no field of its own
                page("tools:[]", extra='related:$R[29]=[{slug:"bob-server",' + bob + "}],"),  # another server's field
                page("tools:[]", extra='related:[{server:{id:"2",slug:"alice-server",' + bob + "}}],"),
                page("tools:[]", extra='observer:{id:"2",slug:"alice-server",' + bob + "},"),
                page("tools:[{" + bob + "}]"),  # nested inside the server, not its own
                data(
                    match("repoUrl:null", i="other", slug="other", extra="related:[" + nested + "],")
                ),  # a nested match
                page(real, slug="someone-else"),  # the server is not the page's
                page(real, i="someone-else"),  # no match for the page
                data(match(real), match("repoUrl:null")),  # two matches for the page
                data(match(real), match("repoUrl:null").replace("{i:", '{"i":')),
                data(match(real), match('repoUrl:"x"+"y"').replace("{i:", "{i: ")),
                data(
                    match(real), match("repoUrl:null").replace("#servers#alice-server", "#servers#alice-\\u0073erver")
                ),
                data(match(real) + " && null"),  # not a plain list element
                data(match(real), tail=X.CALL + " && null"),
                data(match(real), tail=X.CALL + "x"),
                data(match(real), tail=X.CALL + " // c\u2028&& null;"),
                data(match(real), tail=X.CALL + ";"),
                data(match(real), before=";"),
                data(match(real), before="if(false){x=1;", tail=X.CALL + ";}"),
                data(match("repoUrl:null"), tail=X.CALL + ";x=1," + router + ";"),  # a second assignment
                page("repoUrl:null") + S(router.replace("$_TSR.router", "$_TSR .router")),
                page(real).replace("$_TSR.router=", "x=1,$_TSR.router="),
                page(real).replace("$R[0]=", ""),  # a block, not an object: the function returns nothing
                data(match(real), tail=")($R)"),  # not the router's call
                S(X.TSR_BEFORE + X.ROUTER + state(match(real)) + X.CALL),  # start-up code without the closing code
                S(X.ROUTER + state(match("repoUrl:null")) + X.CALL + X.TSR_AFTER),  # closing code without start-up code
                three.replace(S(X.TSR_AFTER[1:]), ""),  # the closing script missing
                three.replace(S(X.TSR_BEFORE[:-1]), ""),  # the start-up script missing
                three.replace("buffer:[]}", "buffer:[],x:1}"),  # changed start-up code
                "<!--" + page("repoUrl:null").replace("<!--$-->", "") + "-->",  # commented out: never runs
                page(real).replace('part="">$_TSR', 'part="" type="text/plain">$_TSR'),  # not a script that runs
                page(real + "," + bob),
                page(real + ",repoUrl:null"),
                page("repoUrl:null," + real),  # two fields
                page(real + ", repoUrl:null"),
                page(real + ',"repoUrl":null'),
                page(real + ',"repo\\u0055rl":null'),
                page("repoUrl:false"),
                page("repoUrl:123"),
                page("repoUrl:undefined"),
                page("repoUrl:$R[12]"),
                page('repoUrl:"https://github.com/bob/thing"+"-v2"'),  # not a plain string
                page('repoUrl:"https://github.com/bob/thing\\"/../../alice/other"'),  # an escape in the value
                page(real, slug="alice-\\u0073erver"),
                page(real + ",x:foo()"),  # a call: not the literal syntax
                page(real).replace(X.CALL, ""),  # the state never closes
                page(real + ",tools:[}"),  # brackets that do not match
                page(real) + page(real),  # the data written twice
                page(real) + "<p>$_TSR.router</p>",  # $_TSR named elsewhere in the page
                "<pre>" + router + "</pre>",  # an example outside a data script
                "<textarea>" + page(real) + "</textarea>",
                "<title>" + page(real) + "</title>",  # text, never run
                "<template>" + page(real) + "</template>",
                page(real) + "<plaintext>",  # markup not followed
                page("repoUrl:null") + '<script>const a="<!--";' + router + ';const b="-->"</script>',
                page('note:"a\nb",' + real),
                page('note:"a\rb",' + real),  # a line break inside a string
                real,
            )
        ):  # no data script at all
            self.assertEqual(X.page_repo(body, "alice-server"), (False, None), n)

    def test_docker_project_is_read_whole(self):
        def tar(yaml):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as t:
                data = yaml.encode()
                info = tarfile.TarInfo("mcp-registry-main/servers/x/server.yaml")
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
            return buf.getvalue()

        for proj in (
            '"https://github.com/bob/thing\'/../../alice/other"',
            "https://github.com/bob/thing'/../../alice/other",
            "'https://github.com/bob/thing\"/../../alice/other'",
            "https://github.com/bob/thing%20/../../alice/other",
        ):
            self.assertEqual(X.parse_docker(tar(f"name: x\nsource:\n  project: {proj}\n")), [], proj)
        self.assertEqual(
            X.parse_docker(tar('source:\n  project: "https://github.com/o/r.git"  \n  directory: src/x # c\n')),
            [("https://github.com/o/r/tree/HEAD/src/x", "x")],
        )
        self.assertEqual(
            X.parse_docker(tar("source:\n  project: https://github.com/o/r # main\n")),
            [("https://github.com/o/r", "x")],
        )
        for y in (
            "source:\n  project: https://github.com/bob/thing\n    /../../alice/other\n",  # value goes on below
            "source:\n  project: https://github.com/bob/thing?tab=readme\n  directory: tools/mcp\n",
            "source:\n  project: https://github.com/bob/thing#x\n  directory: tools/mcp\n",
            "source:\n  project: https://github.com/bob/thing/tree/main/x\n",
            "source:\n  project: >\n    https://github.com/bob/thing\n",
            'source:\n  project: "https://github.com/bob/thing\n',
        ):
            self.assertEqual(X.parse_docker(tar(y)), [], y)
        self.assertEqual(
            X.parse_docker(tar('source:\n  project: "https://github.com/o/r" # main\n  branch: x\n')),
            [("https://github.com/o/r", "x")],
        )
        for y in (
            "source:\n  project: https://github.com/bob/thing\n\n    /../../alice/other\n",  # after a blank line
            "source:\n  project: https://github.com/bob/thing\n  directory: |-\n    tools/mcp\n",  # a block value
            "source:\n  project: https://github.com/bob/thing\n  directory: [tools]\n",
            "source:\n  project: https://github.com/bob/thing\n   directory: tools\n",  # another indent
            "source:\n  project: https://github.com/bob/thing\n  project: https://github.com/alice/other\n",
            "source:\n  project: &p https://github.com/bob/thing\n",
        ):
            self.assertEqual(X.parse_docker(tar(y)), [], y)
        y = "source:\n  project: https://github.com/o/r\n  # package\r  directory: tools/mcp\n"  # a lone CR ends a line
        self.assertEqual(X.parse_docker(tar(y)), [("https://github.com/o/r/tree/HEAD/tools/mcp", "x")])
        self.assertEqual(
            X.parse_docker(tar(y.replace("\n", "\r\n"))), [("https://github.com/o/r/tree/HEAD/tools/mcp", "x")]
        )
        self.assertEqual(
            X.parse_docker(
                tar(
                    "name: x\nsource:\n  # fork\n  project: https://github.com/docker/x\n\n"
                    "  upstream: https://github.com/Orig/x\n  commit: abc\nrun: y\n"
                )
            ),
            [("https://github.com/Orig/x", "x")],
        )  # the original repository, not Docker's fork


class Merge(unittest.TestCase):
    # a full run downloads a fresh Registry; with the directory cache lost it keeps
    # the last run's directory servers, and with nothing to keep it stops before publishing
    def test_fresh_registry_with_lost_cache_keeps_the_last_runs_servers(self):
        p, last = os.path.join(self.d, "registry.json"), os.path.join(self.d, "prev.json")
        write(self.d, "prev.json", self.reg)
        X.merge(last, self.d)
        write(self.d, "registry.json", self.reg)  # fresh download: Registry entries only
        X.merge(p, self.enterContext(tempfile.TemporaryDirectory()), previous=last)
        self.assertEqual(sum(1 for e in json.load(open(p)) if X.listing(e)), 2)

    def test_kept_servers_that_joined_the_registry_are_dropped(self):
        p = os.path.join(self.d, "registry.json")
        write(self.d, "registry.json", self.reg)
        X.merge(p, self.d)
        cur = json.load(open(p)) + [reg_entry("io.github.bob/thing", "https://github.com/bob/thing")]
        write(self.d, "registry.json", cur)
        X.merge(
            p, self.enterContext(tempfile.TemporaryDirectory())
        )  # cache lost: the kept list must not repeat bob/thing
        self.assertEqual([e["server"]["name"] for e in json.load(open(p)) if X.listing(e)], ["github.com/erin/e"])

    def test_stops_before_publishing_far_fewer_than_last_time(self):
        write(self.d, "registry.json", self.reg)
        write(self.d, "expect.json", {"count": 500})
        with self.assertRaises(SystemExit):
            X.merge(os.path.join(self.d, "registry.json"), self.d, expect=os.path.join(self.d, "expect.json"))
        write(self.d, "expect.json", {"count": 3})  # below 100: a small count never stops the run
        X.merge(os.path.join(self.d, "registry.json"), self.d, expect=os.path.join(self.d, "expect.json"))

    # the check counts the pages the built site really has
    # only a build that went live moves the baseline
    def test_the_baseline_is_the_count_that_is_live(self):
        import http.server, threading, functools

        def site(n):
            d = self.enterContext(tempfile.TemporaryDirectory())
            for i in range(n):
                os.makedirs(os.path.join(d, "mcp", "api", "github.com", f"o{i}"))
                write(os.path.join(d, "mcp", "api", "github.com", f"o{i}"), "r.json", {})
            X.stamp(d)
            return d

        live = site(240)  # the deployed site
        self.assertEqual(json.load(open(os.path.join(live, "mcp", "directories.json"))), {"count": 240})
        srv = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=live)
        )
        srv.RequestHandlerClass.log_message = lambda *a: None
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{srv.server_port}/mcp/directories.json"
            site(120)  # built and stamped, then the upload failed: never served
            with self.assertRaises(SystemExit):
                X.check_pages(site(60), url)  # still checked against the 240 that are live
            self.assertEqual(X.check_pages(site(130), url), 130)
            self.assertEqual(X.published(url.replace("directories.json", "none.json")), 0)  # nothing live yet
            for i, bad in enumerate(({}, {"count": -1}, {"count": "240"}, {"count": True}, [1])):
                write(os.path.join(live, "mcp"), f"bad{i}.json", bad)  # answered, but no valid count: not 0
                self.assertIsNone(X.published(url.replace("directories.json", f"bad{i}.json")), bad)
                with self.assertRaises(SystemExit):
                    X.check_pages(site(60), url.replace("directories.json", f"bad{i}.json"), strict=True)
        finally:
            srv.shutdown()
        self.assertIsNone(X.published("https://127.0.0.1:1/mcp/directories.json"))  # not readable now
        self.assertEqual(X.check_pages(site(3), "https://127.0.0.1:1/mcp/directories.json"), 3)  # the build goes on
        with self.assertRaises(SystemExit):  # the deploy stops
            X.check_pages(site(3), "https://127.0.0.1:1/mcp/directories.json", strict=True)

    # a lost directory cache never removes the servers already found
    def test_missing_or_shrunken_lists_keep_the_servers_already_found(self):
        p = os.path.join(self.d, "registry.json")
        write(self.d, "registry.json", self.reg)
        X.merge(p, self.d)
        found = [e for e in json.load(open(p)) if X.listing(e)]
        empty = self.enterContext(tempfile.TemporaryDirectory())
        X.merge(p, empty)  # cache lost
        self.assertEqual([e for e in json.load(open(p)) if X.listing(e)], found)
        write(empty, "lists.json", {"lists": {}})  # lists present but nearly empty
        X.merge(p, empty)
        self.assertEqual([e for e in json.load(open(p)) if X.listing(e)], found)

    def setUp(self):
        self.d = self.enterContext(tempfile.TemporaryDirectory())
        write(
            self.d,
            "mcpso.json",
            {
                "pages": {
                    "https://mcp.so/servers/in-registry": {
                        "repo": "https://github.com/Alice/Tool"
                    },  # case differs from the Registry
                    "https://mcp.so/servers/new": {"repo": "https://github.com/Bob/Thing"},
                    "https://mcp.so/servers/mono": {"repo": "https://github.com/carol/mono/tree/main/pkg"},
                    "https://mcp.so/servers/sub-in-registry": {"repo": "https://github.com/dave/mono"},
                }
            },
        )
        write(
            self.d,
            "lists.json",
            {
                "lists": {
                    "awesome-mcp-servers": [
                        ["https://github.com/bob/thing", "Does things"],
                        ["https://github.com/erin/e", ""],
                    ],
                    "docker-mcp-registry": [["https://github.com/bob/thing", "thing"]],
                }
            },
        )
        self.reg = [
            reg_entry("io.github.alice/tool", "https://github.com/alice/tool"),
            reg_entry("io.github.dave/pkg", "https://github.com/dave/mono", "packages/pkg"),
        ]

    def test_only_repositories_missing_from_the_registry(self):
        ext = X.external_entries(self.reg, self.d)
        self.assertEqual([e["server"]["name"] for e in ext], ["github.com/bob/thing", "github.com/erin/e"])
        bob = ext[0]
        self.assertEqual(bob["server"]["title"], "Bob/Thing")
        self.assertEqual(bob["server"]["repository"]["url"], "https://github.com/Bob/Thing")
        self.assertEqual(bob["server"]["description"], "Does things")
        self.assertEqual(
            [s["id"] for s in X.listing(bob)["sources"]], ["awesome-mcp-servers", "docker-mcp-registry", "mcp.so"]
        )
        self.assertEqual(
            X.listing(bob)["sources"][1]["url"], "https://github.com/docker/mcp-registry/tree/main/servers/thing"
        )

    def test_names_never_look_like_a_registry_namespace(self):
        for e in X.external_entries(self.reg, self.d):
            n = e["server"]["name"]
            self.assertTrue(n.startswith("github.com/") and n == n.lower(), n)
            self.assertFalse(n.split("/")[0].startswith("io."))

    def test_merging_twice_gives_the_same_file(self):
        p = os.path.join(self.d, "registry.json")
        write(self.d, "registry.json", self.reg)
        X.merge(p, self.d)
        once = open(p).read()
        X.merge(p, self.d)
        self.assertEqual(open(p).read(), once)
        self.assertEqual(sum(1 for e in json.load(open(p)) if X.listing(e)), 2)


def listed(name="github.com/bob/thing", repo="https://github.com/Bob/Thing"):
    return {
        "server": {
            "name": name,
            "title": "Bob/Thing",
            "description": "d",
            "repository": {"url": repo, "source": "github"},
        },
        "_meta": {X.LISTING: {"sources": [{"id": "mcp.so", "url": "https://mcp.so/servers/new"}]}},
    }


def gh(**kw):
    g = {
        "owner": "Bob",
        "repo": "Thing",
        "subfolder": None,
        "public": True,
        "readme": "README.md",
        "readme_bytes": 4000,
        "readme_has_setup": True,
        "license_file": "LICENSE",
        "security_file": "SECURITY.md",
        "changelog_file": "CHANGELOG.md",
        "claim": None,
        "declares": None,
        "archived": False,
        "pushed_at": "2026-12-01T00:00:00Z",
        "releases": 3,
    }
    g.update(kw)
    return g


class Scoring(unittest.TestCase):
    def test_everything_else_met_gives_87_with_namespace_open(self):
        sig = {
            "github": gh(),
            "packages": [
                {
                    "type": "npm",
                    "identifier": "thing",
                    "version": None,
                    "exists": True,
                    "version_found": False,
                    "versions": 3,
                    "license": "MIT",
                    "last_release": "2026-12-01T00:00:00Z",
                }
            ],
        }
        r = S.evaluate(listed(), sig, NOW)
        self.assertEqual(r["status"]["namespace"], "miss")
        self.assertEqual(r["status"]["ownership"], "na")
        self.assertEqual(r["status"]["version_match"], "na")
        self.assertEqual(r["status"]["distribution"], "pass")
        self.assertEqual(r["score"], 87)  # 65 of 75 applicable points: 100 needs the official Registry
        self.assertEqual(r["tips"][0]["id"], "namespace")
        self.assertEqual(r["listed_in"][0]["id"], "mcp.so")
        self.assertIsNone(r["registry_status"])
        self.assertEqual(r["kind"], "package")
        self.assertEqual(r["packages"], [{"type": "npm", "id": "thing"}])

    def test_no_package_found_reads_as_a_tip_for_a_repository(self):
        r = S.evaluate(listed(), {"github": gh(), "packages": []}, NOW)
        self.assertEqual(r["status"]["distribution"], "miss")
        tip = next(t for t in r["tips"] if t["id"] == "distribution")
        self.assertNotIn("server.json", tip["en"])
        self.assertTrue(all(not S.BANNED.search(t["en"] + t["zh"]) for t in r["tips"]))

    def test_namespace_is_not_passed_by_a_name_made_from_the_repository(self):
        # the old io.github.<owner>/<repo> idea would have passed ownership for free: it must stay not applicable
        e = listed("io.github.bob/thing")
        r = S.evaluate(e, {"github": gh(), "packages": []}, NOW)
        self.assertEqual(r["status"]["ownership"], "na")
        self.assertEqual(r["status"]["namespace"], "miss")

    def test_registry_entries_are_scored_exactly_as_before(self):
        e = reg_entry("io.github.bob/thing", "https://github.com/Bob/Thing")
        r = S.evaluate(e, {"github": gh(), "packages": []}, NOW)
        self.assertEqual(r["status"]["namespace"], "pass")
        self.assertEqual(r["status"]["ownership"], "pass")
        self.assertIsNone(r["listed_in"])
        self.assertFalse(any(t["id"] == "namespace" for t in r["tips"]))


class DetectPackages(unittest.TestCase):
    def setUp(self):
        self.saved = (SC.repo_tree, SC.get_json, SC.http)
        SC.repo_tree = lambda o, r: ("c", {"package.json", "pyproject.toml"})
        SC.get_json = lambda u, **k: {"name": "@bob/thing"}
        SC.http = lambda u, **k: (200, b'[project]\nname = "bob-thing"\nversion = "1"\n')

    def tearDown(self):
        SC.repo_tree, SC.get_json, SC.http = self.saved

    def test_only_packages_that_point_back_count(self):
        npm = lambda n, v: {"exists": True, "repository": "git+https://github.com/bob/thing.git"}
        pypi = lambda n, v: {
            "exists": True,
            "repository": "https://github.com/bob/thing-extra",
        }  # a different repository
        got = SC.detect_packages("Bob", "Thing", npm, pypi)
        self.assertEqual([(p["type"], p["identifier"]) for p in got], [("npm", "@bob/thing")])

    def test_private_package_json_is_not_a_package(self):
        SC.get_json = lambda u, **k: {"name": "thing", "private": True}
        got = SC.detect_packages(
            "Bob",
            "Thing",
            lambda n, v: {"exists": True, "repository": "github.com/bob/thing"},
            lambda n, v: {"exists": False},
        )
        self.assertEqual(got, [])

    def test_points_back_is_exact(self):
        self.assertTrue(SC._points_back("git+ssh://git@github.com:Bob/Thing.git", "bob", "thing"))
        self.assertFalse(SC._points_back("https://github.com/bob/thing2", "bob", "thing"))
        self.assertFalse(SC._points_back(None, "bob", "thing"))
        self.assertTrue(SC._points_back("github:bob/thing", "bob", "thing"))

    # only an address on github.com itself points back
    def test_a_page_elsewhere_that_mentions_the_path_does_not_point_back(self):
        for u in (
            "https://notgithub.com/bob/thing",
            "https://example.org/docs/github.com/bob/thing",
            "https://github.com.evil.io/bob/thing",
            "bob/thing",
            # an address of another host that carries a GitHub address in its query, and a path
            # that climbs out of the repository
            "https://example.org/?refs=abc,https://github.com/bob/thing",
            "https://github.com/bob/thing/../../alice/other",
            "https://github.com/bob/thing/%2e%2e/x",
            "https://github.com/bob/thing/tree/../../../alice/other",  # anywhere in the path
            # a browser reads a backslash as "/"
            "https://github.com/bob/thing/..\\..\\alice/other",
            "https://github.com/bob/thing/..%5C..%5Calice/other",
            # browsers drop tabs and line breaks inside an address
            "https://github.com/bob/thing/\t../../alice/other",
            "https://github.com/bob/thing/\n../../alice/other",
            # a space inside one address
            "https://github.com/bob/thing /../../alice/other",
        ):
            self.assertFalse(SC._points_back(u, "bob", "thing"), u)

    # npm or GitHub not answering is pending, never "no package"
    def test_a_package_registry_that_does_not_answer_is_pending(self):
        got = SC.detect_packages("Bob", "Thing", lambda n, v: {"exists": SC.UNKNOWN}, lambda n, v: {"exists": False})
        self.assertEqual([(p["type"], p["exists"]) for p in got], [("npm", SC.UNKNOWN)])
        r = S.evaluate(listed(), {"github": gh(), "packages": got}, NOW)
        self.assertEqual(r["status"]["distribution"], "unknown")
        self.assertTrue(SC._incomplete({"github": gh(), "packages": got}))
        SC.repo_tree = lambda o, r: SC.UNKNOWN
        self.assertEqual(SC.detect_packages("Bob", "Thing")[0]["exists"], SC.UNKNOWN)

    def test_climbing_out_names_the_other_repository_not_this_one(self):
        self.assertFalse(SC._points_back("https://github.com/bob/thing/../../alice/other", "alice", "other"))

    # an npm timeout must not cost the license and version points it may carry
    def test_license_and_versions_wait_for_a_package_not_read_yet(self):
        bare = gh(license_file=None, changelog_file=None, releases=0)
        ok = [
            {
                "type": "npm",
                "identifier": "thing",
                "version": None,
                "exists": True,
                "version_found": False,
                "versions": 3,
                "license": "MIT",
                "last_release": "2026-12-01T00:00:00Z",
            }
        ]
        late = [{"type": "npm", "identifier": "thing", "version": None, "exists": SC.UNKNOWN}]
        a = S.evaluate(listed(), {"github": bare, "packages": ok}, NOW)
        b = S.evaluate(listed(), {"github": bare, "packages": late}, NOW)
        self.assertEqual(a["score"], 87)
        for c in ("distribution", "license", "versions"):
            self.assertEqual(b["status"][c], "unknown", c)
            self.assertNotIn(c, [t["id"] for t in b["tips"]])
        self.assertTrue(b["score"] is None or b["score"] >= 87 - 1)

    # a newer release may be in the package not read yet
    def test_maintenance_waits_for_a_package_not_read_yet(self):
        old = gh(pushed_at="2024-01-01T00:00:00Z")
        late = [{"type": "npm", "identifier": "thing", "version": None, "exists": SC.UNKNOWN}]
        r = S.evaluate(listed(), {"github": old, "packages": late}, NOW)
        self.assertEqual(r["status"]["recent"], "unknown")
        fresh = S.evaluate(listed(), {"github": gh(), "packages": late}, NOW)
        self.assertEqual(fresh["status"]["recent"], "pass")  # already full marks: nothing to wait for

    def test_pyproject_name_after_other_keys(self):
        self.assertEqual(SC._pyproject_name('[project]\nauthors = [{name = "A"}]\nname = "pkg"\n'), "pkg")
        self.assertIsNone(SC._pyproject_name('[tool.x]\nname = "not-it"\n'))


class Elsewhere(unittest.TestCase):
    def test_lookup_publisher_is_the_owner(self):
        self.assertEqual(L.publisher("github.com/acme-labs/tool"), "acme-labs")
        w = L.word_postings(listed("github.com/acme/tool"))
        self.assertNotIn("com", w)
        self.assertEqual(w["acme"], 4)

    def test_lookup_finds_it_by_repository(self):
        self.assertIn(L.norm("gh", "https://github.com/bob/thing"), L.keys_of(listed()["server"]))

    def test_early_claim_snapshot_holds_registry_servers_only(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "registry.json", [reg_entry("io.github.alice/tool", "https://github.com/alice/tool"), listed()])
            write(d, "signals.json", {})
            C.main(os.path.join(d, "claims.json"), os.path.join(d, "registry.json"), os.path.join(d, "signals.json"))
            self.assertEqual(json.load(open(os.path.join(d, "early-snapshot.json")))["names"], ["io.github.alice/tool"])

    def test_page_names_where_it_was_found_and_the_index_counts_apart(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "registry.json", [reg_entry("io.github.alice/tool", "https://github.com/alice/tool"), listed()])
            write(
                d,
                "signals.json",
                {
                    "io.github.alice/tool": {"github": gh(owner="alice", repo="tool")},
                    "github.com/bob/thing": {"github": gh()},
                },
            )
            os.makedirs(os.path.join(d, "src"))
            write(
                os.path.join(d, "src"),
                "lists.json",
                {"lists": {}, "synced_at": {"awesome-mcp-servers": "2026-12-18T03:00:00Z"}},
            )
            out = os.path.join(d, "site")
            build.main(
                os.path.join(d, "registry.json"),
                os.path.join(d, "signals.json"),
                out,
                True,
                sources_dir=os.path.join(d, "src"),
            )
            page = open(os.path.join(out, "mcp", "s", "github.com", "bob", "thing", "index.html")).read()
            self.assertIn(
                'Discovered via</span><span lang="zh-CN">发现来源</span>: <a href="https://mcp.so/servers/new">mcp.so</a>',
                page,
            )
            self.assertIn("No matching entry was found in the official MCP Registry", page)
            self.assertNotIn("nofollow", page.split("Discovered via")[1].split("</p>")[0])  # crawlable credit
            reg_page = open(os.path.join(out, "mcp", "s", "io.github.alice", "tool", "index.html")).read()
            self.assertNotIn("Discovered via", reg_page)
            idx = open(os.path.join(out, "mcp", "index.html")).read()
            self.assertIn("1 servers in the official MCP Registry", idx)
            self.assertIn("+ 1 repositories discovered in other directories", idx)
            self.assertIn('read</span><span lang="zh-CN">读取于</span> 2026-12-18', idx)
            api = json.load(open(os.path.join(out, "mcp", "api", "github.com", "bob", "thing.json")))
            self.assertEqual(api["listed_in"], [{"id": "mcp.so", "url": "https://mcp.so/servers/new"}])
            index = json.load(open(os.path.join(out, "mcp", "api", "index.json")))
            self.assertEqual(index["fields"][5], "registry")
            self.assertEqual(
                {row[0]: row[5] for row in index["servers"]},
                {"io.github.alice/tool": True, "github.com/bob/thing": False},
            )
            report = json.load(open(os.path.join(out, "mcp", "report", "data.json")))
            self.assertEqual(RP.compare(report, RP.headline(index["servers"])), [])  # what report.py verify checks


class ScanOrder(unittest.TestCase):
    """servers from other directories never delay the Registry's own work."""

    def setUp(self):
        self.saved = (SC.server_signals, SC.changed_servers)
        self.order = []

        def fake(e, use_api):
            self.order.append(e["server"]["name"])
            return {
                "name": e["server"]["name"],
                "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "entry_fp": S.entry_fingerprint(e),
            }

        SC.server_signals, SC.changed_servers = fake, (lambda old, use_api, **kwargs: set())
        self.d = self.enterContext(tempfile.TemporaryDirectory())

    def tearDown(self):
        SC.server_signals, SC.changed_servers = self.saved

    def run_collect(self, reg, old):
        write(self.d, "reg.json", reg)
        write(self.d, "sig.json", old)
        self.order.clear()
        SC.collect(os.path.join(self.d, "reg.json"), os.path.join(self.d, "sig.json"), workers=1)
        return list(self.order)

    def test_registry_rechecks_come_before_new_directory_servers(self):
        stale = reg_entry("io.github.a/stale", "https://github.com/a/stale")
        reg = [listed("github.com/x/new", "https://github.com/x/new"), stale]
        old = {"io.github.a/stale": {"checked_at": "2026-01-01T00:00:00Z", "entry_fp": S.entry_fingerprint(stale)}}
        self.assertEqual(self.run_collect(reg, old), ["io.github.a/stale", "github.com/x/new"])

    def test_new_directory_servers_are_capped_per_day_across_runs(self):
        saved = SC.EXT_NEW_PER_DAY
        SC.EXT_NEW_PER_DAY = 3
        try:
            reg = [listed(f"github.com/x/r{i}", f"https://github.com/x/r{i}") for i in range(5)]
            first = self.run_collect(reg, {})
            self.assertEqual(len(first), 3)
            sig = json.load(open(os.path.join(self.d, "sig.json")))
            self.assertTrue(all(v.get("first_checked") for v in sig.values()))
            write(self.d, "reg.json", reg)
            self.order.clear()
            SC.collect(os.path.join(self.d, "reg.json"), os.path.join(self.d, "sig.json"), workers=1)
            self.assertEqual(self.order, [])  # a second run on the same day adds no more
            # servers that left their directory still count for today
            write(self.d, "reg.json", reg[3:])
            self.order.clear()
            SC.collect(os.path.join(self.d, "reg.json"), os.path.join(self.d, "sig.json"), workers=1)
            self.assertEqual(self.order, [])
        finally:
            SC.EXT_NEW_PER_DAY = saved


class EarlyClaimSettling(unittest.TestCase):
    """only Registry checks decide whether Early Claim places may be settled."""

    def test_directory_checks_do_not_dilute_the_failure_rate(self):
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        reg = [reg_entry(f"io.github.a/r{i}", f"https://github.com/a/r{i}") for i in range(10)]
        reg += [listed(f"github.com/x/r{i}", f"https://github.com/x/r{i}") for i in range(30)]
        sig = {
            e["server"]["name"]: {"checked_at": now, "github": {"claim": SC.UNKNOWN if i < 1 else None}}
            for i, e in enumerate(reg)
        }  # 1 of 10 Registry checks unreadable: 10%, above the 5% limit
        seen = {}
        saved, env = C.update, os.environ.get("MCP_OFFICIAL")
        C.update = lambda *a, **k: seen.setdefault("settle", a[7] if len(a) > 7 else k.get("settle"))
        os.environ["MCP_OFFICIAL"] = "1"
        try:
            with tempfile.TemporaryDirectory() as d:
                write(d, "registry.json", reg)
                write(d, "signals.json", sig)
                C.main(
                    os.path.join(d, "claims.json"), os.path.join(d, "registry.json"), os.path.join(d, "signals.json")
                )
        finally:
            C.update = saved
            if env is None:
                os.environ.pop("MCP_OFFICIAL", None)
            else:
                os.environ["MCP_OFFICIAL"] = env
        self.assertIs(seen["settle"], False)


if __name__ == "__main__":
    unittest.main()
