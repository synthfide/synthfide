import contextlib
import io
import json
import os
import random
import re
import shlex
import subprocess
import tempfile
import unittest
from unittest import mock

import split
import verify


def site(root, names, extra=()):
    for p in (
        [f"mcp/s/{n}/index.html" for n in names]
        + [f"mcp/api/{n}.json" for n in names]
        + [f"mcp/badge/{n}.svg" for n in names]
        + list(extra)
    ):
        f = os.path.join(root, p)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w") as fh:
            fh.write(p)


class Split(unittest.TestCase):
    def setUp(self):
        self.old = (split.CAP, split.GROUP)
        split.CAP, split.GROUP = 300, 200  # small limits, so a few hundred files need several Workers and routes

    def tearDown(self):
        split.CAP, split.GROUP = self.old

    def build(self, names, live=None):
        d = self.enterContext(tempfile.TemporaryDirectory())
        site(
            os.path.join(d, "site"),
            names,
            [
                "index.html",
                "zh/index.html",
                "mcp/index.html",
                "mcp/api/index.json",
                "agents/a/x.dev/index.html",
                "assets/site.css",
            ],
        )
        plan = split.main(os.path.join(d, "site"), os.path.join(d, "out"), ["a.test", "b.test"], live)
        return d, plan

    def names(self, n, seed=1):
        r = random.Random(seed)
        heads = ["io.github.", "io.github.m", "com.", "ai.", "dev.worker"]
        return sorted(
            {
                r.choice(heads) + "".join(r.choice("abcmsAC-_0") for _ in range(6)) + "/" + "x" * r.randint(1, 3)
                for _ in range(n)
            }
        )

    def test_every_file_is_routed_to_the_worker_that_holds_it(self):
        d, plan = self.build(self.names(700))
        self.assertGreater(len(plan["workers"]), 3)
        table = {
            r["pattern"].split("/", 1)[1][:-1]: r["worker"]
            for r in plan["routes"]
            if r["pattern"].startswith("a.test/")
        }
        for p in split.files(os.path.join(d, "site")):
            url = p[: -len("index.html")] if p.endswith("/index.html") else p
            w = table[split.resolve(url, table)]
            self.assertTrue(os.path.exists(os.path.join(d, "out", w, "public", p)), p)

    def test_no_worker_over_the_limit_and_routes_alike_on_every_host(self):
        d, plan = self.build(self.names(900, 2))
        self.assertTrue(all(n <= split.CAP for n in plan["held"].values()))
        a = sorted((r["pattern"][7:], r["worker"]) for r in plan["routes"] if r["pattern"].startswith("a.test/"))
        b = sorted((r["pattern"][7:], r["worker"]) for r in plan["routes"] if r["pattern"].startswith("b.test/"))
        self.assertEqual(a, b)
        self.assertIn(("*", "synthfide-site-00"), a)

    def test_directories_have_room_for_shared_and_moving_files(self):
        paths = [f"{prefix}{i:05d}/index.html" for prefix in ("mcp/browse/", "agents/page/") for i in range(1600)]
        workers = split.pack(split.plan(paths))
        self.assertEqual(sum(len(fs) for worker in workers for _, fs in worker), len(paths))
        self.assertTrue(all(sum(len(fs) for _, fs in worker) <= split.CAP for worker in workers))
        self.assertLessEqual(self.old[0] + 900 + 2, 19000)

    def test_route_patterns_have_no_infix_wildcard(self):
        _, plan = self.build(self.names(500, 3))
        for r in plan["routes"]:
            self.assertEqual(r["pattern"].count("*"), 1)
            self.assertTrue(r["pattern"].endswith("*"))

    def test_moved_route_keeps_its_files_on_the_old_worker_until_the_routes_move(self):
        names = self.names(700, 4)
        _, plan = self.build(names)
        pat, w = next(
            (r["pattern"].split("/", 1)[1][:-1], r["worker"])
            for r in plan["routes"]
            if r["pattern"].startswith("a.test/mcp/s/") and r["worker"] != "synthfide-site-00"
        )
        other = next(x for x in plan["workers"] if x not in (w, "synthfide-site-00"))
        d, plan2 = self.build(names, live={pat: other})
        self.assertGreater(plan2["held"][other], plan["held"][other])

    def test_the_explorers_page_has_a_route_of_its_own(
        self,
    ):  # synthfide.com/explorer* belongs to another Worker, which cannot serve it
        d = self.enterContext(tempfile.TemporaryDirectory())
        site(os.path.join(d, "site"), self.names(20), ["index.html", "explorers/index.html"])
        routes = {
            r["pattern"]: r["worker"]
            for r in split.main(os.path.join(d, "site"), os.path.join(d, "out"), ["a.test"])["routes"]
        }
        self.assertTrue(
            os.path.exists(os.path.join(d, "out", routes["a.test/explorers*"], "public", "explorers", "index.html"))
        )

    def test_a_page_is_also_held_where_its_address_without_the_slash_goes(self):  # /mcp/browse was a 404
        d = self.enterContext(tempfile.TemporaryDirectory())
        pages = ["index.html", "mcp/index.html", "mcp/browse/index.html", "mcp/browse/a/index.html"]
        for live in (None, {"": "synthfide-site-00", "mcp/browse/": "synthfide-site-01"}):
            site(os.path.join(d, "site"), self.names(20), pages)
            plan = split.main(os.path.join(d, "site"), os.path.join(d, "out"), ["a.test"], live)
            table = {r["pattern"].split("/", 1)[1][:-1]: r["worker"] for r in plan["routes"]}
            for url in ("mcp/browse", "mcp/browse/"):
                w = table[split.resolve(url, table)]
                self.assertTrue(
                    os.path.exists(os.path.join(d, "out", w, "public", "mcp", "browse", "index.html")), (live, url)
                )
        self.assertEqual(split.slash_edges(pages, split.matcher(set(table))), ["mcp/browse/index.html"])

    def test_the_address_without_the_slash_keeps_answering_while_routes_move(self):
        paths = ["index.html", "mcp/browse/index.html"]
        live = [
            {"": "synthfide-site-00", "mcp/browse/": "synthfide-site-01"},
            {"": "synthfide-site-02", "mcp/browse/": "synthfide-site-01"},
        ]  # an interrupted switch
        _, held = split.allocate(paths, live)
        for w in ("synthfide-site-00", "synthfide-site-01", "synthfide-site-02"):
            self.assertIn("mcp/browse/index.html", held[w])

    def test_headers_file_keeps_cors_and_hides_the_preview_host(self):
        d, plan = self.build(self.names(50, 5))
        h = open(os.path.join(d, "out", plan["workers"][0], "public", "_headers")).read()
        self.assertIn("Access-Control-Allow-Origin: *", h)
        self.assertIn("https://preview.synthfide.com/*\n  X-Robots-Tag: noindex", h)

    def test_every_worker_has_the_404_page(self):  # a missing page used to be an empty 404 on the Workers but the first
        d = self.enterContext(tempfile.TemporaryDirectory())
        site(os.path.join(d, "site"), self.names(700, 7), ["404.html", "index.html"])
        plan = split.main(os.path.join(d, "site"), os.path.join(d, "out"), ["a.test"])
        for w in plan["workers"]:
            self.assertTrue(os.path.exists(os.path.join(d, "out", w, "public", "404.html")), w)
            self.assertIn('not_found_handling = "404-page"', open(os.path.join(d, "out", w, "wrangler.toml")).read())

    def test_thousands_of_agent_profiles_are_split_too(self):  # 6,907 profiles stopped the first deploy with them
        d = self.enterContext(tempfile.TemporaryDirectory())
        names = self.names(100, 8)
        site(
            os.path.join(d, "site"),
            names,
            [f"agents/a/a{i}.dev/index.html" for i in range(400)]
            + [f"agents/api/a{i}.dev.json" for i in range(400)]
            + ["index.html", "agents/index.html"],
        )
        plan = split.main(os.path.join(d, "site"), os.path.join(d, "out"), ["a.test"])
        self.assertTrue(all(n <= split.CAP + 1 for n in plan["held"].values()))
        self.assertTrue(any(r["pattern"].startswith("a.test/agents/a/") for r in plan["routes"]))

    def test_site_takes_only_the_listed_files_from_the_repository(self):
        # 2026-12-24: every source file was published too, and a page template of the owner Worker reached Google
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        copy = "xargs -a deploy/public-files.txt cp -r --parents -t "
        for name in ("mcp-score.yml", "mcp-score-dryrun.yml"):
            with open(os.path.join(root, ".github", "workflows", name), encoding="utf-8") as f:
                flow = f.read()
            self.assertEqual(flow.count(copy + "_site\n"), 1, name)
            self.assertNotIn("rsync", flow, name)
        d = self.enterContext(tempfile.TemporaryDirectory())
        subprocess.run(shlex.split(copy) + [d], check=True, cwd=root)
        got = split.files(d)
        self.assertEqual(
            [p for p in got if p.endswith(".html")],
            [
                "404.html",
                "check-first/index.html",
                "explorers/index.html",
                "index.html",
                "privacy/index.html",
                "records/index.html",
                "terms/index.html",
                "zh/index.html",
            ],
        )
        kinds = {os.path.splitext(p)[1] for p in got}
        self.assertLessEqual(
            kinds, {".html", ".css", ".js", ".json", ".txt", ".png", ".svg", ".webp", ".ico", ".woff2"}
        )

    def test_plan_is_the_same_for_the_same_site(self):
        names = self.names(600, 6)
        _, a = self.build(names)
        _, b = self.build(names)
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))


class Verify(unittest.TestCase):
    def test_web_analytics_beacon_is_not_a_difference(self):  # 157 pages "differed" on the first preview check
        page = b'<p>x</p>\n<script src="../mcp.js"></script>\n</body>\n</html>\n'
        served = page.replace(
            b"</body>",
            b'<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/'
            b'vce70" integrity="sha512-UK==" data-cf-beacon=\'{"version":"2024.11.0"}\' '
            b'crossorigin="anonymous"></script>\n</body>',
        )
        self.assertEqual(verify.served_file(served), page)
        self.assertEqual(verify.served_file(page), page)


if __name__ == "__main__":
    unittest.main()


class VerifyRetries(unittest.TestCase):
    """PR 25: the check failed when the runner's network dropped for 35 s; it now waits it out."""

    def test_network_drop_is_retried(self):
        import verify

        calls = []

        class Resp:
            status = 200
            headers = {}

            def read(self):
                return b"ok"

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def open_(req, timeout):
            calls.append(1)
            if len(calls) < 5:
                raise OSError(101, "Network is unreachable")
            return Resp()

        with mock.patch.object(verify.opener, "open", open_), mock.patch.object(verify.time, "sleep") as sleep:
            self.assertEqual(verify.get("https://x/")[:2], (200, b"ok"))
        self.assertEqual(len(calls), 5)
        self.assertGreaterEqual(sum(c.args[0] for c in sleep.call_args_list), 40)

    def test_gives_up_after_the_last_try(self):
        import verify

        def open_(req, timeout):
            raise OSError(101, "Network is unreachable")

        with mock.patch.object(verify.opener, "open", open_), mock.patch.object(verify.time, "sleep"):
            self.assertRaises(OSError, verify.get, "https://x/")


class VerifyWaits(unittest.TestCase):
    """23 December: nine pages were still the ones from before the deploy, twenty seconds after it."""

    def check(self, late):
        """Runs the check on a site of two files, where the first `late` answers for a page are old ones."""
        with tempfile.TemporaryDirectory() as d:
            for n in ("a/index.html", "b/index.html"):
                os.makedirs(os.path.join(d, n[0]))
                with open(os.path.join(d, n), "w") as f:
                    f.write("new")
            plan = os.path.join(d, "plan.json")
            with open(plan, "w") as f:
                json.dump({"routes": []}, f)
            asked = {}

            def get(url):
                if "no.such" in url or "no-such" in url or "none" in url:
                    return 404, b"", {}
                if not url.endswith("/"):
                    return 307, b"", {"Location": url[len("https://x") :] + "/"}
                asked[url] = asked.get(url, 0) + 1
                return (
                    200,
                    b"old" if url.endswith("/a/") and asked[url] <= late else b"new",
                    {"Access-Control-Allow-Origin": "*"},
                )

            with (
                mock.patch.object(verify, "get", get),
                mock.patch.object(verify.time, "sleep"),
                mock.patch.object(verify.split, "files", lambda _: ["a/index.html", "b/index.html"]),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                return verify.main(d, plan, "https://x", 2), asked

    def test_an_old_page_is_asked_again(self):
        ok, asked = self.check(2)
        self.assertTrue(ok)
        self.assertEqual(asked, {"https://x/a/": 3, "https://x/b/": 1})

    def test_a_page_that_stays_different_fails(self):
        self.assertFalse(self.check(99)[0])


class Static(unittest.TestCase):
    """The small Worker for the often edited files (static.py)."""

    def test_serves_the_home_pages_styles_and_scripts(self):
        import static

        fs = static.files()
        for p in (
            "index.html",
            "zh/index.html",
            "records/index.html",
            "check-first/index.html",
            "assets/records.js",
            "assets/records-dawn.js",
            "assets/dawn.css",
            "agents/dawn.css",
            "mcp/dawn.css",
            "mcp/dawn.js",
            "llms.txt",
            "assets/site.css",
            "mcp/mcp.css",
            "mcp/mcp.js",
            "agents/agents.css",
        ):
            self.assertIn(p, fs)
        self.assertTrue(fs["mcp/mcp.js"].startswith(b"window.SF_RULES="))

    def home_during_deploy(self, static_first):
        from pathlib import Path
        import subprocess
        import static

        host = "example.com"
        files = static.files()
        payload = dict(
            host=host,
            patterns=sorted(static.patterns([host])),
            staticFirst=static_first,
            pages={static.url(p): files[p].decode() for p in ("index.html", "zh/index.html")},
            directory=files["mcp/mcp.js"].decode(),
            search=files["assets/search.js"].decode(),
        )
        run = subprocess.run(
            ["node", str(Path(__file__).with_name("home_deploy.mjs"))],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        results = json.loads(run.stdout)
        self.assertEqual([r["path"] for r in results], ["", "zh/"])
        return results

    def test_new_home_with_old_site_search(self):
        for result in self.home_during_deploy(True):
            self.assertTrue(result["enabled"], result)
            self.assertEqual(result["targets"], ["npx demo"], result)
            self.assertEqual(result["scripts"], [], result)

    def test_new_home_with_old_site_menu_and_feedback(self):
        for result in self.home_during_deploy(True):
            self.assertEqual(result["menu"], ["true", "false"], result)
            self.assertEqual(result["feedback"], 1, result)

    def test_old_home_with_new_site_search_and_menu(self):
        for result in self.home_during_deploy(False):
            self.assertEqual(result["scripts"], [["https://example.com/mcp/mcp.js?v=274109c7c7", "site"]])
            self.assertTrue(result["enabled"], result)
            self.assertEqual(result["targets"], ["npx demo"], result)
            self.assertEqual(result["menu"], ["true", "false"], result)
            self.assertEqual(result["feedback"], 1, result)

    def test_switching_static_workers_keeps_search_available_after_each_route(self):
        import routes
        import static

        host = "example.com"
        old = {
            host + suffix: {"pattern": host + suffix, "id": suffix, "script": "synthfide-static-old"}
            for suffix in ("/", "/zh/", "/mcp/mcp.js")
        }
        moved = set()
        homes = {host + "/" + r["path"]: r for r in self.home_during_deploy(True)}

        def update(method, path, payload):
            self.assertEqual(method, "PUT")
            moved.add(payload["pattern"])
            if payload["pattern"] in homes:
                result = homes[payload["pattern"]]
                self.assertEqual(result["scripts"], [])
                self.assertEqual(result["targets"], ["npx demo"])
                self.assertEqual(result["menu"], ["true", "false"])

        with (
            mock.patch.object(routes, "zone_id", return_value="z"),
            mock.patch.object(routes, "routes", return_value=list(old.values())),
            mock.patch.object(routes, "call", side_effect=update),
            mock.patch.object(static, "patterns", return_value=set(old)),
        ):
            static.routes([host])
        self.assertEqual(moved, set(old))

    def test_home_pages_load_their_files_from_the_same_worker(self):
        # an exact route never matches an address with ?v=..., which then reached the big Workers' older
        # copy, so the new home showed without its new styles until the next full site build
        import re
        import static
        from urllib.parse import urljoin, urlsplit

        files = static.files()
        pats = static.patterns(["synthfide.com"])
        for page in ("index.html", "zh/index.html", "check-first/index.html"):
            base = "https://synthfide.com/" + static.url(page)
            refs = re.findall(r'<(?:link[^>]+href|script[^>]+src)="([^"]+)"', files[page].decode("utf-8"))
            local = [
                u
                for u in map(lambda r: urlsplit(urljoin(base, r)), refs)
                if u.netloc == "synthfide.com" and u.path.endswith((".css", ".js"))
            ]
            self.assertTrue(local, page)
            for u in local:
                self.assertIn(u.netloc + u.path + (("?" + u.query) if u.query else ""), pats, (page, u.geturl()))

    def test_a_changed_icon_gets_a_new_address_on_every_page(self):
        # browsers kept showing the old logo in the tab after the icon file had changed
        import re
        import static

        files = static.files()
        icons = lambda page: re.findall(
            r'<link rel="(?:icon|apple-touch-icon)"[^>]* href="[./]*([^"]+)"', page.decode("utf-8")
        )
        for page in [p for p in files if p.endswith(".html")]:
            self.assertTrue(icons(files[page]), page)
            for icon in icons(files[page]):
                self.assertRegex(icon, r"^assets/[\w-]+\.[0-9a-f]{10}\.(ico|png)$", page)
                self.assertEqual(files[icon], files[re.sub(r"\.[0-9a-f]{10}\.", ".", icon)], page)
        page = b'<link rel="icon" href="../assets/favicon.ico">'
        old, new = (
            static.with_current_icons({"zh/index.html": page, "assets/favicon.ico": data}) for data in (b"old", b"new")
        )
        self.assertNotEqual(icons(old["zh/index.html"]), icons(new["zh/index.html"]))

    def test_the_icon_is_also_at_the_usual_address(self):
        # /favicon.ico answered 404, so services that look there for the site's icon found none
        import static

        files = static.files()
        self.assertEqual(files["favicon.ico"], files["assets/favicon.ico"])
        self.assertIn("synthfide.com/favicon.ico", static.patterns(["synthfide.com"]))

    def test_pages_and_the_pictures_they_show_are_published_together(self):
        # the home page went live with new medals half an hour before the medals themselves
        import re
        import static
        from urllib.parse import urljoin, urlsplit

        files = static.files()
        shown = set()
        for page in [p for p in files if p.endswith(".html")]:
            for ref in re.findall(r'<img[^>]+src="([^"]+)"', files[page].decode("utf-8")):
                u = urlsplit(urljoin("https://synthfide.com/" + static.url(page), ref))
                if u.netloc == "synthfide.com":
                    self.assertIn(u.path[1:], files, page)
                    shown.add(re.sub(r"^assets/gallery/[0-9a-f]{10}/", "assets/", u.path[1:]))
        # the search result adds its medal in the browser, for any of these tiers
        script = files["assets/search.js"].decode("utf-8")
        folder, ext = re.search(r"src='/([^']+/)'\+d\.tier\+'(\.\w+)'", script).groups()
        tiers = re.findall(r"(\w+):tr\(", re.search(r"tiers:\{(.*?)\}", script).group(1))
        self.assertEqual(len(tiers), 6)
        for t in tiers:
            self.assertIn(folder + t + ext, files)
        self.assertEqual(
            {f"assets/planets/{t}-large.webp" for t in tiers}, {p for p in shown if p.endswith("-large.webp")}
        )

    def test_gallery_versions_are_exact_routes_and_only_aliases_are_immutable(self):
        import hashlib, re, static

        fs = static.files()
        routes = static.patterns(["example.com"])
        for page in ("index.html", "zh/index.html"):
            html = fs[page].decode()
            self.assertNotRegex(html, r"assets/(art|planets)/[^\s]+\.webp\?v=")
            aliases = set(re.findall(r"assets/gallery/[0-9a-f]{10}/[\w/-]+\.webp", html))
            self.assertEqual(52, len(aliases))  # desktop and mobile
            for alias in aliases:
                _, _, version, original = alias.split("/", 3)
                self.assertIn("example.com/" + alias, routes)
                self.assertEqual(fs[alias], fs["assets/" + original])
                self.assertEqual(version, hashlib.sha256(fs[alias]).hexdigest()[:10])
        self.assertIn(
            "/assets/gallery/*\n  ! Cache-Control\n  Cache-Control: public, max-age=31536000, immutable", static.HEADERS
        )
        self.assertEqual(1, static.HEADERS.count("immutable"))

    def test_new_files_are_routed_before_the_deploy_and_served_files_are_left_alone(self):
        import routes
        import static
        import verify

        pats = {"example.com/", "example.com/a.webp", "example.com/moved.webp"}
        answers = {"https://example.com/a.webp": 404, "https://example.com/moved.webp": 200}
        with (
            mock.patch.object(routes, "zone_id", return_value="z"),
            mock.patch.object(routes, "routes", return_value=[{"pattern": "example.com/", "id": "1"}]),
            mock.patch.object(routes, "call") as call,
            mock.patch.object(static, "patterns", return_value=pats),
            mock.patch.object(verify, "get", side_effect=lambda u: (answers[u], b"", {})),
        ):
            static.ahead(["example.com"])
        call.assert_called_once_with(
            "POST", "/zones/z/workers/routes", {"pattern": "example.com/a.webp", "script": static.WORKER}
        )
        steps = open(
            os.path.join(os.path.dirname(__file__), "..", "..", ".github", "workflows", "site-static.yml")
        ).read()
        self.assertLess(
            steps.index("static.py ahead"),
            steps.index('"$GITHUB_WORKSPACE/deploy/cloudflare/clock/node_modules/.bin/wrangler" deploy'),
        )
        self.assertLess(
            steps.index('"$GITHUB_WORKSPACE/deploy/cloudflare/clock/node_modules/.bin/wrangler" deploy'),
            steps.index("static.py routes"),
        )

    def test_every_step_that_reads_the_account_is_given_it(self):
        folder = os.path.join(os.path.dirname(__file__), "..", "..", ".github", "workflows")
        checked = 0
        for name in sorted(os.listdir(folder)):
            text = open(os.path.join(folder, name)).read()
            above = text.split("\n    steps:")[0]
            for step in re.split(r"\n      - ", text)[1:]:
                for word, needs in (
                    ("routes.py live", "ACCOUNT_ID"),
                    ("routes.py apply", "ACCOUNT_ID"),
                    ("routes.py ", "API_TOKEN"),
                    ("static.py ahead", "API_TOKEN"),
                    ("static.py routes", "API_TOKEN"),
                    ("/d1_schema.py", "API_TOKEN"),
                    ("cloudflare/deploy.sh", "ACCOUNT_ID"),
                    ("cloudflare/deploy.sh", "API_TOKEN"),
                ):
                    if word in step.split("run:", 1)[-1] and "run:" in step:
                        checked += 1
                        self.assertIn(f"CLOUDFLARE_{needs}: ", step + above, f"{name}: {step.splitlines()[0]}")
        self.assertGreater(checked, 5)

    def test_every_route_is_exact_so_it_wins_over_the_big_workers(self):
        import static

        pats = static.patterns(["synthfide.com"])
        self.assertIn("synthfide.com/", pats)
        self.assertIn("synthfide.com/zh/", pats)
        self.assertIn("synthfide.com/check-first/", pats)
        self.assertFalse([p for p in pats if "*" in p])
        self.assertLess(len(pats) * 2 + 2 * 120, 1000)  # routes per zone: both hosts, beside the big Workers

    def test_build_writes_a_worker_with_short_browser_cache(self):
        import static

        with tempfile.TemporaryDirectory() as d:
            static.build(d)
            with open(os.path.join(d, "wrangler.toml")) as fh:
                self.assertIn(f'name = "{static.WORKER}"', fh.read())  # synthfide-static, or -pr in a pull request
            self.assertTrue(static.WORKER.startswith(static.FAMILY))
            with open(os.path.join(d, "public", "_headers")) as fh:
                h = fh.read()
            self.assertIn("max-age=60\n", h)
            self.assertIn("Access-Control-Allow-Origin: *", h)
            self.assertTrue(os.path.exists(os.path.join(d, "public", "mcp", "mcp.js")))

    def test_verify_leaves_these_files_to_the_static_check(self):
        import static

        with tempfile.TemporaryDirectory() as d:
            for p in ("index.html", "assets/site.css", "mcp/s/a/index.html"):
                os.makedirs(os.path.dirname(os.path.join(d, p)) or d, exist_ok=True)
                with open(os.path.join(d, p), "w") as fh:
                    fh.write("x")
            kept = [p for p in split.files(d) if p not in static.paths()]
            self.assertEqual(kept, ["mcp/s/a/index.html"])

    def test_a_change_to_anything_the_home_page_is_built_from_publishes_it(self):
        import re

        root = os.path.join(os.path.dirname(__file__), "..", "..")
        builder = open(os.path.join(root, "site", "build.py")).read()
        used = [
            f"mcp-score/{m}.py"
            for m in re.findall(r"^from (\w+) import", builder, re.M)
            if os.path.exists(os.path.join(root, "mcp-score", m + ".py"))
        ]
        self.assertIn("mcp-score/site_search.py", used)
        flow = open(os.path.join(root, ".github", "workflows", "site-static.yml")).read()
        # the two lists that start it, as the lines in force: a line commented out does not count
        lists = {
            name: re.findall(r'^      - "([^"]+)"$', body, re.M)
            for name, body in re.findall(
                r"^  (push|pull_request):.*\n(?:    (?!paths:).*\n)*    paths:\n((?:      .*\n)+)",
                flow.split("\njobs:")[0],
                re.M,
            )
        }
        self.assertEqual(set(lists), {"push", "pull_request"})
        for name, listed in lists.items():
            for p in [*used, "site/build.py", "site/cases.json", "check-first/index.html", "agents/home-examples.json"]:
                self.assertIn(p, listed, name)

    def test_a_merge_skips_the_site_build_only_for_files_the_static_worker_publishes(self):
        import re

        root = os.path.join(os.path.dirname(__file__), "..", "..", ".github", "workflows")
        score = open(os.path.join(root, "mcp-score.yml")).read()
        ignored = re.search(r"paths-ignore: \[(.*?)\]", score, re.S).group(1)
        ignored = [x.strip().strip('"') for x in ignored.replace("\n", " ").split(",")]
        published = open(os.path.join(root, "site-static.yml")).read()
        for p in ignored:
            if p != "mcp-server/**":
                self.assertIn(f'- "{p}"', published, p)
