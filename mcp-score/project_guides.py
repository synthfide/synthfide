"""Project preparation and claim instructions for the tool directory."""

from html import escape

PREPARE = (
    """Help me get my MCP server ready for the Synthfide MCP Transparency Score (synthfide.com). The score uses 12 checks of public, verifiable project information. GitHub stars, downloads and brand size do not count, and closed-source hosted servers can earn full marks.

Look at this repository and tell me which items are already in place and which are missing:
1. Published to the official MCP Registry (registry.modelcontextprotocol.io).
2. The Registry entry links to the source repository or homepage.
3. Check for any of these ownership signals. The io.github account matches the owner of the public, readable repository. Or that repository declares the exact registered name in server.json (name), package.json (mcpName) or the README (mcp-name). Or, for a domain-based name, the service runs on that domain or a subdomain.
4. A README that says what the server does and how to use it.
5. A license (LICENSE file or package license field).
6. Version history: at least 2 releases or a CHANGELOG.
7. A security reporting channel (SECURITY.md).
8. The package is published (npm, PyPI, GHCR), or the HTTPS endpoint is declared.
9. The package version declared in server.json is published.
10. Install or connection steps for at least one MCP client.
11. The repository is active, not archived.
12. Maintenance within the last 6 months.

For each missing item, suggest the smallest change and draft it. Use only facts from this repository or facts I confirm. Ask me before you edit files, commit or publish anything.""",
    """帮我让我的 MCP 服务器为 Synthfide MCP 透明度分（synthfide.com）做好准备。这个分数用 12 项检查衡量公开、可核验的项目信息；GitHub stars、下载量和品牌大小都不计分，闭源的托管服务也能拿满分。

请查看这个仓库，告诉我下面哪些已经具备、哪些还缺：
1. 已发布到官方 MCP Registry（registry.modelcontextprotocol.io）。
2. Registry 条目链接到了源码仓库或主页。
3. 核对归属，满足一项即可。登记名中 io.github 后的账号与公开可读的仓库所有者一致。或该仓库在 server.json 的 name、package.json 的 mcpName 或 README 的 mcp-name 中写明完全一致的登记名。或使用域名登记，服务地址位于该域名或其子域名下。
4. README 说明了这个服务器做什么、怎么用。
5. 有许可证（LICENSE 文件或包里的 license 字段）。
6. 有版本记录：至少 2 个 release，或者有 CHANGELOG。
7. 有安全问题报告渠道（SECURITY.md）。
8. 包已发布（npm、PyPI、GHCR），或声明了 HTTPS 端点。
9. server.json 里声明的包版本已经发布。
10. 至少写明一种 MCP 客户端的安装或连接步骤。
11. 仓库处于活跃状态，没有归档。
12. 最近 6 个月内有维护。

对每一项缺少的内容，给出最小的改动并起草出来。只使用这个仓库里的事实或我确认过的事实。修改文件、提交或发布任何内容之前，先问我。""",
)

CLAIM = (
    """Claim my MCP server on Synthfide (synthfide.com) for me.

1. Find the server name in server.json or package.json "mcpName" in this repository and confirm it with me.
2. Call the claim_server tool of the Synthfide MCP server (https://mcp.synthfide.com/mcp) with that name. Without the tool, read https://mcp.synthfide.com/claim/start?name=<name>
3. Do the first listed step you can finish yourself. Show me any change before you commit or push, and never send any token, key or password to Synthfide.
4. Verify with claim_server (action "verify", with the same method, plus the gist URL for a gist). Without the tool, POST https://mcp.synthfide.com/claim/verify with JSON such as {"name":"<name>","method":"<method>"} (<method> is the method of the step you did, as step 2 lists it: file, dns or gist; add "gist":"<gist URL>" for a gist). Tell me the result it returns.""",
    """帮我在 Synthfide（synthfide.com）认领我的 MCP 服务器。

1. 在这个仓库的 server.json 或 package.json 的 "mcpName" 里找到服务器名称，先和我确认。
2. 调用 Synthfide MCP 服务器（https://mcp.synthfide.com/mcp）的 claim_server 工具，name 填这个名称。没有这个工具就读取 https://mcp.synthfide.com/claim/start?name=<名称>
3. 从列出的步骤里选第一个你自己能完成的去做。提交或推送之前先把改动给我看，不要把任何 token、密钥或密码发给 Synthfide。
4. 用 claim_server 核验（action 填 "verify"，method 和刚才一致，用 gist 时附上 gist 链接）。没有这个工具就 POST https://mcp.synthfide.com/claim/verify，JSON 例如 {"name":"<名称>","method":"<方式>"}（<方式> 填你做的那一步在第 2 步结果里标明的方式：file、dns 或 gist；用 gist 时再加 "gist":"gist 链接"）。告诉我返回的结果。""",
)


def prompt(T, key, texts):
    return (
        f'<div class="prompt"><div class="bar"><b>{T("Text to send", "要发的话")}</b>'
        f'<button class="copy" type="button" data-copy-lang="{key}">{T("Copy", "复制")}</button></div>'
        f'<blockquote id="{key}-en" lang="en">{escape(texts[0])}</blockquote>'
        f'<blockquote id="{key}-zh-CN" lang="zh-CN">{escape(texts[1])}</blockquote></div>'
    )


def developers(T, root):
    return f'''<section id="developers"><h2>{T("Get started", "开始使用")}</h2>
<div class="grid3">
<div class="card"><h3>{T("Find your server", "找到你的服务器")}</h3><p>{T("Search for your server to see its score, the evidence behind each check and what to add next.", "搜索你的服务器，查看分数、每项检查的证据，以及接下来可以补什么。")}</p><a href="{root}mcp/">{T("Find your server", "查找你的服务器")} →</a></div>
<div class="card"><h3>{T("Let your AI check", "让AI去查")}</h3><p>{T("Send one text to your AI assistant. Ask it to check tools and agents with Synthfide before proceeding.", "给你的 AI 助手发一段话，请它在装工具或连接智能体前先用 Synthfide 查一下。")}</p><a href="{root}mcp/use/">{T("Get the text to send", "拿到要发的话")} →</a></div>
<div class="card"><h3>{T("Check another agent", "查对方")}</h3><p>{T("Type its name, website or ID: see who it is, and which websites say they sent it.", "输入对方的名字、网址或编号，查清它是谁、哪些网站说派了它。")}</p><a href="{root}agents/">{T("Check another agent", "去查对方")} →</a></div>
</div></section>
<section id="prepare"><h2>{T("Send this to your coding agent to get your MCP server ready", "把这段话发给<wbr>你的编程智能体，<wbr>让 MCP 服务器准备好")}</h2>
<p class="lead">{T("Paste this into your coding agent's chat inside your MCP server's repository. It checks your project against the 12 checks and drafts the missing pieces, asking you before it changes anything.", "在你的 MCP 服务器仓库里，把这段话发给你的编程智能体。它会按 12 项检查逐项核对，并起草缺少的部分，改动任何东西之前都会先问你。")}</p>
{prompt(T, "prepare-prompt", PREPARE)}
<details id="claim-guide" class="fold"><summary>{T("Ask your coding agent to claim your tool", "请编程智能体帮你认领工具")}</summary>
{prompt(T, "claim-prompt", CLAIM)}</details></section>'''
