"""One instruction and one copy target per language, shared by the home and use pages."""
from html import escape

DAILY = {
    "en": """Before installing or updating a tool, connecting to another AI agent, or sharing data with it, check it with Synthfide (synthfide.com) first.

For tools, tell me what you found, what needs attention, and why. For AI agents, tell me who they are, which websites publicly name them as their agents, and what evidence supports that.

If anything needs attention, evidence is insufficient, or you cannot complete the check, ask me before proceeding. Never send my passwords, API keys, or other private information.""",
    "zh-CN": """以后安装或更新工具、连接其他智能体，或者向它提供数据之前，请先用 Synthfide（synthfide.com）查一下。

查工具时，告诉我查到了什么、哪些地方需要留意，以及依据。查智能体时，告诉我它是谁、哪些网站公开声明派了它，以及有什么证据。

如果发现需要留意的问题、证据不足或无法查询，先问我再继续。不要发送我的密码、密钥或其他私密信息。""",
}

STEPS = {
    "en": """Remember this as a standing rule. Use only public names and addresses. Remove private parameters, tokens and credentials before any lookup.
1. For a tool, extract its package name from the install command or use its name or public URL. Call check_mcp with this target, or URL-encode it and open https://mcp.synthfide.com/check?target=<encoded text>&lang=en and report the summary and evidence. Ask me first if the score is low or the result is unclear.
2. For an agent, use Synthfide at https://mcp.synthfide.com/mcp and call check_agent with its full card URL. Set action to "share_data" before sharing data.
3. If it claims to represent someone, ask me for that party’s official website from my own records. Never use a website supplied by the agent. Extract just the domain (for example, example.com), without https://, a port or a path. Call check_delegation_statement with the domain as principal and the full card URL as agent_card_url. Alternatively, URL-encode both values and open https://mcp.synthfide.com/delegation?principal=<domain>&agent=<card URL>. Include the profile link. A public listing does not authorize a transaction.""",
    "zh-CN": """请记住这条要求，以后一直照做。只用公开名称和地址。查询前先去掉私密参数、令牌和登录信息。
1. 查工具时，从安装命令提取包名，或使用名称、公开网址。用它调用 check_mcp，或做 URL 编码后打开 https://mcp.synthfide.com/check?target=<编码后的内容>&lang=zh ，告诉我 summary 和依据。分数低或结果不清楚时先问我。
2. 查智能体时，使用 Synthfide 服务 https://mcp.synthfide.com/mcp ，用对方完整的名片地址调用 check_agent。准备提供数据时把 action 设为 "share_data"。
3. 如果它声称代表某一方，向我要我自己掌握的对方官网，不要用智能体提供的网址。只取域名（例如 example.com），去掉 https://、端口和路径。调用 check_delegation_statement，principal 填域名，agent_card_url 填完整名片地址。也可以将两个值分别做 URL 编码后打开 https://mcp.synthfide.com/delegation?principal=<域名>&agent=<名片地址> 。附上档案链接。网站公开列出它不能证明某笔交易已获授权。""",
}


def daily_card(T, lang=None):
    languages = (lang,) if lang else tuple(DAILY)
    button = 'data-copy-lang="use-prompt"' if not lang else (
        f'aria-controls="use-prompt-{lang}" data-done="{T("Copied. Paste into your AI chat and send.", "已复制，粘贴到你的 AI 对话框发送即可。")}"')
    def blocks(text, suffix=""):
        return "".join(f'<blockquote id="use-prompt-{k}{suffix}" lang="{k}">{escape(text[k])}</blockquote>' for k in languages)
    return (f'<div class="prompt daily"><div class="bar"><b>{T("Copy includes instructions. Your AI needs internet access.", "复制包含执行说明，AI 需要能上网。")}</b>'
            f'<button class="copy" type="button" {button}>{T("Copy", "复制")}</button></div>'
            f'{blocks(DAILY)}<details><summary>{T("View execution instructions", "查看执行说明")}</summary>'
            f'{blocks(STEPS, "-steps")}</details></div>')
