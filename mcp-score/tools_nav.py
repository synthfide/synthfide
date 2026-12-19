"""Every tool page on the site, in the order people look for them: each footer links all of them,
so any tool is at most one step from any page (tests/test_site_rules.py checks it)."""
# The top bar on every page, in English and Chinese; site/build.py and build.py both read it.
NAV = (("", "Home", "首页"), ("mcp/", "MCP scores", "MCP 透明度分"), ("agents/", "Check an agent", "调查智能体"), ("mcp/report/", "Report", "生态报告"),
       ("mcp/early/", "Early Claim", "早期认领"), ("mcp/use/", "Use with your AI", "让你的 AI 来查"))

TOOLS = (
    ("mcp/", "Check an MCP server", "查 MCP 服务器"),
    ("agents/", "Check an agent", "调查智能体"),
    ("mcp/use/", "Let your AI check first", "让你的 AI 来查"),
    ("mcp/early/", "Early Claim", "早期认领"),
    ("mcp/improved/", "Most improved this week", "本周进步榜"),
    ("agents/verify/", "Show an agent is yours", "证明智能体是你的"),
    ("mcp/report/", "Ecosystem report", "生态报告"),
)
