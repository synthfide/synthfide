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
    REMOTE = I.install({"name": "com.acme/mcp", "remotes": [{"type": "streamable-http", "url": "https://mcp.acme.com/mcp"}]})

    def pane(self, html, app):
        return html.split(f'data-pane="{app}"')[1].split('<div class="pane"')[0]

    def test_text_for_your_ai_comes_first_and_brings_synthfide(self):
        html = BD.server_page(server(install=self.INST), "../../../../")
        card = html.split('id="install"')[1]
        self.assertLess(card.index('data-copy-lang="ai"'), card.index('data-tab="cursor"'))
        for en in (True, False):
            p = I.agent_prompt(self.INST["links"], [], en)
            block = json.loads(p.split("\n\n")[1])
            self.assertEqual(list(block["mcpServers"]), ["synthfide", "demo"])  # Synthfide first, there for the next one
            self.assertEqual(block["mcpServers"]["demo"], {"command": "npx", "args": ["-y", "demo@1.2.3"]})
        self.assertNotIn("synthfide lets you", I.agent_prompt(I.SELF_LINKS, [], True))  # our own card adds only itself
        self.assertIn("这段话也会装上 Synthfide", card)

    def test_copy_buttons_hold_no_markup(self):
        html = I.card_html(self.REMOTE, BD.T, BD.escape)
        for b in re.findall(r'<button class="copy"[^>]*>', html):
            self.assertNotIn("<span", b)
            self.assertNotIn("data-done", b)  # both languages on one page: mcp.js says "Copied" in the one shown

    def test_keys_are_asked_for_never_made_up(self):
        keyed = I.install({"name": "com.acme/mcp", "remotes": [{"type": "sse", "url": "https://acme.com/sse", "headers": [{"name": "X-Key", "isRequired": True, "isSecret": True}]}]})
        zh = I.agent_prompt(keyed["links"], keyed["keys"], False)
        self.assertIn('"X-Key": "YOUR_X_KEY"', zh)
        self.assertIn("请向我要，不要自己编", zh)
        self.assertIn("never make it up", I.agent_prompt(keyed["links"], keyed["keys"], True))

    def test_one_app_at_a_time_and_every_app_has_steps(self):
        html = I.card_html(self.REMOTE, BD.T, BD.escape)
        for app in ("cursor", "vscode", "claude", "chatgpt", "grok", "workbuddy", "qwen", "kimi"):
            self.assertIn(f'data-tab="{app}"', html, app)
            self.assertIn(f'data-pane="{app}"', html, app)
        js = open(os.path.join(ROOT, "mcp-score/static/mcp.js"), encoding="utf-8").read()
        self.assertIn(I.INSTALL_JS, js)  # the same script as the home pages
        for f in ("index.html", "zh/index.html"):
            self.assertIn(I.INSTALL_JS, open(os.path.join(ROOT, f), encoding="utf-8").read(), f)
        css = open(os.path.join(ROOT, "mcp-score/static/mcp.css"), encoding="utf-8").read()
        self.assertIn(".js .install .pane{display:none}", css)  # without scripts every app shows

    def test_cursor_and_vscode_say_what_to_do_when_nothing_opens(self):
        html = I.card_html(self.INST, BD.T, BD.escape)
        for app, dl in (("cursor", "https://cursor.com/download"), ("vscode", "https://code.visualstudio.com/download")):
            p = self.pane(html, app)
            self.assertIn('class="nohint" hidden', p)
            self.assertIn(dl, p)
            self.assertIn("data-deep", p)
        self.assertIn('a.closest(".pane").querySelector(".nohint")', I.INSTALL_JS)

    def test_claude_is_one_app(self):
        html = I.card_html(self.REMOTE, BD.T, BD.escape)
        self.assertEqual(html.count('data-tab="claude"'), 1)
        p = self.pane(html, "claude")
        self.assertIn("https://claude.ai/customize/connectors", p)
        self.assertIn("用 Claude Code？", p)
        self.assertIn("Claude Code", self.pane(I.card_html(self.INST, BD.T, BD.escape), "claude"))  # runs on the computer: Claude Code
        self.assertNotIn('data-tab="chatgpt"', I.card_html(self.INST, BD.T, BD.escape))  # those apps take addresses only

    def test_steps_are_complete_and_careful(self):
        theirs = I.card_html(self.REMOTE, BD.T, BD.escape)
        ours = I.card_html(I.SELF_INSTALL, BD.T, BD.escape, is_self=True)
        g = self.pane(theirs, "chatgpt")
        for x in ("https://chatgpt.com/plugins", "Create as a plugin", "再安装这个新插件", "按这个服务器自己的说明选", "确认信任这个服务器的提供方后，勾选“I understand"):
            self.assertIn(x, g, x)
        self.assertIn("认证方式选“No authentication”", self.pane(ours, "chatgpt"))
        self.assertIn("https://grok.com/connectors", self.pane(theirs, "grok"))
        self.assertIn("确认信任这个服务器的提供方后，点“信任”", self.pane(theirs, "workbuddy"))
        q = self.pane(theirs, "qwen")
        self.assertIn('qwen mcp add --transport http acme &quot;https://mcp.acme.com/mcp&quot;', q)
        self.assertIn("已有同名的会被替换", q)
        self.assertIn("/mcp-config", self.pane(theirs, "kimi"))
        sse = I.install({"name": "com.acme/mcp", "remotes": [{"type": "sse", "url": "https://acme.com/sse"}]})
        self.assertNotIn("/mcp-config", self.pane(I.card_html(sse, BD.T, BD.escape), "kimi"))  # the older kind needs another choice there
        self.assertIsNone(I.install({"name": "com.acme/mcp", "remotes": [{"type": "streamable-http", "url": "https://acme.com/mcp!x"}]}))

    def test_without_a_safe_way_the_card_points_to_its_own_steps_and_brings_synthfide(self):
        for r in (server(install=None), server()):
            html = BD.server_page(r, "../../../../")
            card = html.split('id="install"')[1]
            self.assertNotIn("cursor://", card)
            self.assertIn('href="https://github.com/example/demo" rel="nofollow noopener"><span lang="en">Open its source page', html)
            self.assertIn("https://github.com/example/demo", card.split('id="ai-zh-CN"')[1])  # the text for one's AI names it too
            self.assertIn("&quot;synthfide&quot;", card)
        html = BD.server_page(server(name=BD.SELF_NAME, install=None), "../../../../")  # our own page always offers itself
        self.assertIn(I.SELF_LINKS["cursor"].replace("&", "&amp;"), html)
        html = BD.server_page(server(install=None, repository=None, listed_in=[{"id": "mcpso", "url": "https://mcp.so/server/demo"}]), "../../../../")
        self.assertIn('href="https://mcp.so/server/demo" rel="nofollow noopener"><span lang="en">Open its directory listing', html)
        html = BD.server_page(server(install=None, repository=None, listed_in=None), "../../../../")
        self.assertIn('href="https://duckduckgo.com/?q=io.github.example%2Fdemo+MCP+server+install" rel="nofollow noopener"><span lang="en">Search for its install instructions', html)

    def test_synthfide_works_in_every_claude_code_project(self):
        self.assertTrue(I.SELF_LINKS["claude_code"].startswith("claude mcp add --scope user --transport http synthfide "))

    def test_no_promise_that_it_always_checks(self):
        html = I.card_html(self.INST, BD.T, BD.escape)
        for t in (html, I.agent_prompt(self.INST["links"], [], True), I.agent_prompt(self.INST["links"], [], False)):
            self.assertNotIn("every time", t)
            self.assertNotIn("每次", t)

    def test_home_pages_and_use_page_add_synthfide(self):
        for f in ("index.html", "zh/index.html"):
            h = open(os.path.join(ROOT, f), encoding="utf-8").read()
            self.assertIn(I.SELF_LINKS["cursor"].replace("&", "&amp;"), h, f)
            self.assertIn(I.SELF_LINKS["vscode"], h, f)
            self.assertIn("https://claude.ai/customize/connectors", h, f)
            self.assertIn('id="add" data-inst', h, f)
        self.assertIn("这台电脑可能还没装 Cursor", open(os.path.join(ROOT, "zh/index.html"), encoding="utf-8").read())
        self.assertIn('class="card install"', BD.use_page("../../"))

    def test_page_text_has_no_jargon(self):
        with open(os.path.join(ROOT, "zh/index.html"), encoding="utf-8") as f:
            rest = f.read().split('id="add"')[1].split('data-pane="kimi"')
            home = rest[0] + rest[1].split("</div>")[0]
        for html in (I.card_html(self.INST, BD.T, BD.escape), I.card_html(self.REMOTE, BD.T, BD.escape), home):
            seen = re.sub(r"<[^>]+>", " ", re.sub(r"<(code|blockquote|pre)[^>]*>.*?</\1>", " ", html, flags=re.S))  # what people read
            for w in ("deeplink", "深度链接", "Registry", "stdio", "JSON", "配置文件", "仓库"):
                self.assertNotIn(w, seen, w)

    def test_build_offers_links_only_from_the_official_entry(self):
        src = open(os.path.join(ROOT, "mcp-score/build.py"), encoding="utf-8").read()
        self.assertIn('r["install"] = None if SRC.listing(e) else INS.install(e.get("server"))', src)


if __name__ == "__main__":
    unittest.main()
