"""One-click install links: built only from what the Registry entry declares, and only when every part is safe."""
import base64, json, os, re, sys, unittest, urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import install as I  # noqa: E402
import build as BD  # noqa: E402
sys.path.insert(0, os.path.dirname(__file__))
from test_server_page import server  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")


def npm(**kw):
    p = {"registryType": "npm", "identifier": "@acme/demo-mcp", "version": "1.2.3", "transport": {"type": "stdio"}}
    p.update(kw)
    return p


def cursor_config(link):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
    return q["name"][0], json.loads(base64.b64decode(q["config"][0]))


def vscode_config(link):
    assert link.startswith("vscode:mcp/install?")
    return json.loads(urllib.parse.unquote(link.split("?", 1)[1]))


class Plan(unittest.TestCase):
    def test_network_address_comes_first(self):
        e = {"name": "com.acme/mcp", "packages": [npm()], "remotes": [{"type": "streamable-http", "url": "https://mcp.acme.com/mcp"}]}
        i = I.install(e)
        self.assertEqual(i["kind"], "remote")
        self.assertEqual(cursor_config(i["links"]["cursor"]), ("acme", {"url": "https://mcp.acme.com/mcp"}))
        self.assertEqual(vscode_config(i["links"]["vscode"]), {"name": "acme", "type": "http", "url": "https://mcp.acme.com/mcp"})
        self.assertEqual(i["links"]["connector"], "https://mcp.acme.com/mcp")
        self.assertEqual(i["links"]["claude_code"], 'claude mcp add --transport http acme "https://mcp.acme.com/mcp"')

    def test_npm_and_pypi_pin_the_declared_version(self):
        i = I.install({"name": "io.github.acme/demo-mcp", "packages": [npm()]})
        self.assertEqual(cursor_config(i["links"]["cursor"])[1], {"command": "npx", "args": ["-y", "@acme/demo-mcp@1.2.3"]})
        self.assertEqual(i["links"]["claude_code"], "claude mcp add demo-mcp -- npx -y @acme/demo-mcp@1.2.3")
        self.assertNotIn("connector", i["links"])  # a package runs on the computer: no Claude connector address
        p = {"registryType": "pypi", "identifier": "acme-mcp", "version": "0.4.0", "transport": {"type": "stdio"}}
        i = I.install({"name": "io.github.acme/acme-mcp", "packages": [p]})
        self.assertEqual(vscode_config(i["links"]["vscode"])["args"], ["acme-mcp==0.4.0"])

    def test_required_keys_are_asked_for_never_filled(self):
        env = [{"name": "ACME_TOKEN", "isRequired": True, "isSecret": True}, {"name": "OPTIONAL_X"}]
        i = I.install({"name": "io.github.acme/demo-mcp", "packages": [npm(environmentVariables=env)]})
        self.assertEqual(i["keys"], ["ACME_TOKEN"])
        self.assertEqual(cursor_config(i["links"]["cursor"])[1]["env"], {"ACME_TOKEN": ""})
        v = vscode_config(i["links"]["vscode"])
        self.assertEqual(v["env"], {"ACME_TOKEN": "${input:key1}"})
        self.assertEqual(v["inputs"], [{"type": "promptString", "id": "key1", "description": "ACME_TOKEN", "password": True}])
        self.assertIn("--env ACME_TOKEN=YOUR_ACME_TOKEN", i["links"]["claude_code"])
        r = {"name": "com.acme/mcp", "remotes": [{"type": "sse", "url": "https://acme.com/sse", "headers": [{"name": "X-Key", "isRequired": True, "isSecret": True}]}]}
        i = I.install(r)
        self.assertNotIn("connector", i["links"])  # Claude's connector box takes an address alone
        self.assertEqual(vscode_config(i["links"]["vscode"])["type"], "sse")

    def test_anything_unsure_gets_no_button(self):
        bad = [
            {"packages": [npm(packageArguments=[{"type": "positional", "value": "x"}])]},
            {"packages": [npm(runtimeArguments=[{"type": "named", "name": "--x"}])]},
            {"packages": [npm(version="latest")]},
            {"packages": [npm(version="^1.0.0")]},
            {"packages": [npm(version=None)]},
            {"packages": [npm(identifier="demo; rm -rf ~")]},
            {"packages": [npm(identifier="Demo'x")]},
            {"packages": [npm(transport={"type": "streamable-http", "url": "http://localhost:3000"})]},
            {"packages": [npm(registryType="oci", identifier="docker.io/acme/demo")]},
            {"packages": [npm(environmentVariables=[{"name": "BASE_URL", "isRequired": True}])]},  # required, not a key
            {"packages": [npm(environmentVariables=[{"name": "MODE", "isRequired": True, "isSecret": True, "default": "x"}])]},
            {"packages": [npm(environmentVariables=[{"name": "BAD NAME", "isRequired": True, "isSecret": True}])]},
            {"packages": [npm(environmentVariables="x")]},
            {"remotes": [{"type": "streamable-http", "url": "http://acme.com/mcp"}]},
            {"remotes": [{"type": "streamable-http", "url": "https://{tenant}.acme.com/mcp", "variables": {"tenant": {}}}]},
            {"remotes": [{"type": "streamable-http", "url": "https://acme.com/mcp'$(id)"}]},
            {"remotes": [{"type": "streamable-http", "url": "https://acme.com/m cp"}]},
            {"remotes": [{"type": "websocket", "url": "https://acme.com/mcp"}]},
            {"remotes": "x"}, {"packages": [None, 3, "x"]}, {},
        ]
        for e in bad:
            e["name"] = "com.acme/mcp"
            self.assertIsNone(I.install(e), e)
        self.assertIsNone(I.install(None))
        self.assertIsNone(I.install({"packages": [npm()]}))  # no name

    def test_short_name(self):
        for n, want in (("com.stripe/mcp", "stripe"), ("io.github.github/github-mcp-server", "github-mcp-server"),
                        ("io.github.getsentry/sentry-mcp", "sentry-mcp"), ("com.cloudflare.mcp/mcp", "cloudflare"),
                        ("ai.acme/My_Tool!", "my-tool"), ("x/---", "mcp-server")):
            self.assertEqual(I.slug(n), want, n)

    def test_synthfide_links(self):
        self.assertEqual(cursor_config(I.SELF_LINKS["cursor"]), ("synthfide", {"url": "https://mcp.synthfide.com/mcp"}))
        self.assertEqual(vscode_config(I.SELF_LINKS["vscode"]), {"name": "synthfide", "type": "http", "url": "https://mcp.synthfide.com/mcp"})
        self.assertEqual(I.SELF_LINKS["connector"], "https://mcp.synthfide.com/mcp")


class Pages(unittest.TestCase):
    INST = I.install({"name": "io.github.example/demo", "packages": [npm(identifier="demo")]})

    def test_server_page_offers_the_server_then_synthfide(self):
        html = BD.server_page(server(install=self.INST), "../../../../")
        self.assertIn('class="card install"', html)
        self.assertIn(I.SELF_LINKS["cursor"].replace("&", "&amp;"), html)  # step two: Synthfide for the same app
        self.assertIn("装进 Cursor", html)
        self.assertIn("Add to VS Code", html)

    def test_without_a_safe_way_the_card_points_to_its_own_steps_and_offers_synthfide(self):
        for r in (server(install=None), server()):
            html = BD.server_page(r, "../../../../")
            self.assertIn('class="card install"', html)
            self.assertNotIn('data-app="cursor" href="cursor://anysphere.cursor-deeplink/mcp/install?name=demo', html)
            self.assertIn('href="https://github.com/example/demo" rel="nofollow noopener"><span lang="en">Open its source page', html)
            self.assertIn(I.SELF_LINKS["cursor"].replace("&", "&amp;"), html)
            self.assertNotIn('class="also"', html)  # shown at once, not after a click
        html = BD.server_page(server(name=BD.SELF_NAME, install=None), "../../../../")  # our own page always offers itself
        self.assertIn(I.SELF_LINKS["cursor"].replace("&", "&amp;"), html)
        self.assertNotIn('class="also"', html)
        html = BD.server_page(server(install=None, repository=None, listed_in=[{"id": "mcpso", "url": "https://mcp.so/server/demo"}]), "../../../../")
        self.assertIn('href="https://mcp.so/server/demo" rel="nofollow noopener"><span lang="en">Open its directory listing', html)
        html = BD.server_page(server(install=None, repository=None, listed_in=None), "../../../../")
        self.assertIn('href="https://duckduckgo.com/?q=io.github.example%2Fdemo+MCP+server+install" rel="nofollow noopener"><span lang="en">Search for its install instructions', html)

    def test_claude_part_also_adds_synthfide(self):
        html = I.card_html(self.INST, BD.T, BD.escape)
        claude = html.split('<details class="claude">')[1].split("</details>")[0]
        self.assertIn(BD.escape(I.SELF_LINKS["claude_code"]), claude)
        self.assertIn(I.SELF_LINKS["connector"], claude)
        self.assertIn(BD.escape(self.INST["links"]["claude_code"]), claude)

    def test_synthfide_shows_after_every_click_for_that_app(self):
        # the page cannot know whether the app finished installing, so a click never hides anything for later
        js = open(os.path.join(ROOT, "mcp-score/static/mcp.js"), encoding="utf-8").read()
        part = js[js.index('document.querySelector(".card.install")'):][:600]
        self.assertNotIn("Storage", part)
        self.assertIn('x.hidden=x.getAttribute("data-app")!==a', part)

    def test_more_apps_take_the_address_of_a_server_without_keys(self):
        remote = I.install({"name": "com.acme/mcp", "remotes": [{"type": "streamable-http", "url": "https://mcp.acme.com/mcp"}]})
        self.assertEqual(remote["links"]["qwen_code"], 'qwen mcp add --transport http acme "https://mcp.acme.com/mcp"')
        self.assertEqual(json.loads(remote["links"]["workbuddy"]), {"mcpServers": {"acme": {"url": "https://mcp.acme.com/mcp"}}})
        html = I.card_html(remote, BD.T, BD.escape)
        more = html.split("更多应用")[1]
        for x in ("https://chatgpt.com/plugins", "https://grok.com/connectors", "/mcp-config", "qwen mcp add --transport http acme",
                  BD.escape(I.SELF_LINKS["qwen_code"])):  # the server, then Synthfide
            self.assertIn(x, more, x)
        self.assertNotIn("更多应用", I.card_html(self.INST, BD.T, BD.escape))  # a package runs on the computer: those apps take addresses only
        keyed = I.install({"name": "com.acme/mcp", "remotes": [{"type": "sse", "url": "https://acme.com/sse", "headers": [{"name": "X-Key", "isRequired": True, "isSecret": True}]}]})
        self.assertNotIn("qwen_code", keyed["links"])
        self.assertNotIn("workbuddy", keyed["links"])
        for f in ("index.html", "zh/index.html"):
            with open(os.path.join(ROOT, f), encoding="utf-8") as fh:
                h = fh.read()
            self.assertIn("https://chatgpt.com/plugins", h, f)
            self.assertIn("https://grok.com/connectors", h, f)
            self.assertIn(BD.escape(I.SELF_LINKS["qwen_code"]), h, f)
            self.assertIn(BD.escape(I.SELF_LINKS["workbuddy"]), h, f)

    def test_more_apps_steps_are_complete_and_careful(self):
        remote = I.install({"name": "com.acme/mcp", "remotes": [{"type": "streamable-http", "url": "https://mcp.acme.com/mcp"}]})
        html = I.card_html(remote, BD.T, BD.escape)
        theirs, ours = html.split("更多应用")[1].split("再加一步")
        self.assertIn("Create as a plugin", theirs)
        self.assertIn("再安装这个新插件", theirs)
        self.assertIn("按这个服务器自己的说明选", theirs)  # another server may ask to sign in
        self.assertNotIn("OAuth or no authentication", html)
        self.assertNotIn("要登录选“OAuth”", html)  # a server may mix both: its own instructions decide
        self.assertIn("认证方式选“No authentication”", ours)  # Synthfide needs no sign-in
        self.assertIn("确认信任这个服务器的提供方后，勾选“I understand", theirs)
        self.assertIn("确认信任这个服务器的提供方后", theirs)
        self.assertIn("已有同名的会被替换", theirs)
        self.assertIn("Cursor 和 VS Code 会先显示", html)
        sse = I.install({"name": "com.acme/mcp", "remotes": [{"type": "sse", "url": "https://acme.com/sse"}]})
        more = I.card_html(sse, BD.T, BD.escape).split("<summary><span lang=\"en\">More apps")[1]
        theirs, ours = more.split("再加一步")
        self.assertNotIn("Kimi", theirs)  # the older kind needs another choice there: neither the title nor the steps name it
        self.assertIn("Kimi Code", ours)  # Synthfide itself is the newer kind
        self.assertIsNone(I.install({"name": "com.acme/mcp", "remotes": [{"type": "streamable-http", "url": "https://acme.com/mcp!x"}]}))

    def test_synthfide_works_in_every_claude_code_project(self):
        self.assertTrue(I.SELF_LINKS["claude_code"].startswith("claude mcp add --scope user --transport http synthfide "))

    def test_no_promise_that_it_always_checks(self):
        for t in I.ALSO:
            self.assertNotIn("every", t)
            self.assertNotIn("每次", t)

    def test_synthfide_page_skips_step_two(self):
        html = BD.server_page(server(name=BD.SELF_NAME, install=I.SELF_INSTALL), "../../../../")
        self.assertIn('class="card install"', html)
        self.assertNotIn('class="also"', html)

    def test_home_pages_and_use_page_add_synthfide(self):
        for f in ("index.html", "zh/index.html"):
            h = open(os.path.join(ROOT, f), encoding="utf-8").read()
            self.assertIn(I.SELF_LINKS["cursor"].replace("&", "&amp;"), h, f)
            self.assertIn(I.SELF_LINKS["vscode"], h, f)
            self.assertIn("https://claude.ai/customize/connectors", h, f)
        self.assertIn('class="card install"', BD.use_page("../../"))

    def test_page_text_has_no_jargon(self):
        with open(os.path.join(ROOT, "zh/index.html"), encoding="utf-8") as f:
            home = f.read().split('id="add"')[1].split("</details>")[0]
        for html in (I.card_html(self.INST, BD.T, BD.escape), home):
            seen = re.sub(r"<[^>]+>", " ", re.sub(r"<(code|blockquote)[^>]*>.*?</\1>", " ", html, flags=re.S))  # what people read
            for w in ("deeplink", "深度链接", "Registry", "stdio", "JSON", "配置文件", "仓库"):
                self.assertNotIn(w, seen, w)

    def test_build_offers_links_only_from_the_official_entry(self):
        src = open(os.path.join(ROOT, "mcp-score/build.py"), encoding="utf-8").read()
        self.assertIn('r["install"] = None if SRC.listing(e) else INS.install(e.get("server"))', src)


if __name__ == "__main__":
    unittest.main()
