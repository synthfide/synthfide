"""Every tool page on the site, in the order people look for them: each footer links all of them,
so any tool is at most one step from any page (tests/test_site_rules.py checks it)."""
# The top bar on every page, in English and Chinese; site/build.py and build.py both read it.
NAV = (
    ("", "Home", "首页"),
    ("mcp/", "MCP scores", "MCP透明分"),
    ("agents/", "Check an agent", "调查智能体"),
    ("mcp/use/", "Let your AI check", "让AI去查"),
)

TOOLS = NAV[1:] + (
    ("mcp/report/", "Ecosystem report", "生态报告"),
    ("mcp/early/", "Early Claim", "早期认领"),
    ("mcp/improved/", "Most improved this week", "本周进步榜"),
    ("agents/verify/", "Show an agent is yours", "证明智能体是你的"),
)


def nav_links(root, tr, home=None):
    return "".join(f'<a href="{root + url if url else home or root}">{tr(en, zh)}</a>' for url, en, zh in NAV)
