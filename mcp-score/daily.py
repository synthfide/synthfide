"""One instruction and one copy target per language, shared by the home and use pages."""

from html import escape

DAILY = {
    "en": """Before installing or updating a tool, connecting to another AI agent, or sharing data with it, check it with Synthfide (synthfide.com) first.

For tools, tell me what you found, what needs attention, and why. For AI agents, tell me who they are, which websites publicly name them as their agents, and what evidence supports that.

If anything needs attention, evidence is insufficient, or you cannot complete the check, ask me before proceeding. Never send my passwords, API keys, or other private information.

Optional, only after I say yes. For setup, only prepare installation and use instructions. I will create the number, set both passwords and save the stop file separately in a trusted environment you cannot see or control. If you control the same terminal, the tool cannot tell who entered the answers. Send Synthfide the result only if I agree separately and this check still allows it. Otherwise, skip the report.""",
    "zh-CN": """以后安装或更新工具、连接其他智能体，或者向它提供数据之前，请先用 Synthfide（synthfide.com）查一下。

查工具时，告诉我查到了什么、哪些地方需要留意，以及依据。查智能体时，告诉我它是谁、哪些网站公开声明派了它，以及有什么证据。

如果发现需要留意的问题、证据不足或无法查询，先问我再继续。不要发送我的密码、密钥或其他私密信息。

以下可选，等我说要再做。你只准备安装和操作说明。我会在你无法查看或控制的独立可信环境中亲自创建编号、设置两个密码并另存停用凭据。若你控制同一终端，工具无法分辨是谁输入的。只有我另行同意，且本次查询仍允许提交结果时，才把使用结果发给 Synthfide。其他情况一律跳过。""",
}

STEPS = {
    "en": """Remember this as a standing rule. Use only public names and addresses. Remove private parameters, tokens and credentials before any lookup. To report a result, use only a valid report.ticket from this check with my separate consent. Never request a replacement or report another way.
1. For a tool, extract its package name from the install command or use its name or public URL. Call check_mcp with this target, or URL-encode it and open https://mcp.synthfide.com/check?target=<encoded text>&lang=en and report the summary and evidence. Ask me first if the score is low or the result is unclear.
2. For an agent, use Synthfide at https://mcp.synthfide.com/mcp and call check_agent with its full card URL. When given a public number, use only their number as agent and the known card as website. Stop and ask me if the current connection is unconfirmed, even with past records. Stop on conflicting information or a disabled number. Use action "connect" for connections. Check again with action "share_data" before sharing or "pay" before paying. If the reply does not match, stop and include the local result as confirmation. For payments, put the actual payment address in expected_payee and the payment network in network. Stop if you cannot verify the payment address.
3. If it claims to represent someone, ask me for that party’s official website from my own records. Never use a website supplied by the agent. Extract just the domain (for example, example.com), without https://, a port or a path. Call check_delegation_statement with the domain as principal and the full card URL as agent_card_url. Alternatively, URL-encode both values and open https://mcp.synthfide.com/delegation?principal=<domain>&agent=<card URL>. Include the profile link. A public listing does not authorize a transaction.""",
    "zh-CN": """请记住这条要求，以后一直照做。只用公开名称和地址。查询前先去掉私密参数、令牌和登录信息。发送使用结果前，先另行征得我的同意，只用本次查询给出的、仍有效的 report.ticket。缺少或失效就跳过，不再申请，也不用其他方式发送。
1. 查工具时，从安装命令提取包名，或使用名称、公开网址。用它调用 check_mcp，或做 URL 编码后打开 https://mcp.synthfide.com/check?target=<编码后的内容>&lang=zh ，告诉我 summary 和依据。分数低或结果不清楚时先问我。
2. 查智能体时，使用 Synthfide 服务 https://mcp.synthfide.com/mcp ，用对方完整的名片地址调用 check_agent。对方给了公开编号时，agent 只填对方编号，website 填已知名片。未确认当前连接时，无论历史如何，先停下来问我。信息冲突或编号停用时停下。连接用 action "connect"。确认答复对不上时停下，带上本地结果 confirmation。改为发资料或付款时，分别用 action "share_data" 或 "pay" 重新检查。付款前，expected_payee 填实际收款地址，network 填付款网络。无法核实收款地址时先停下。
3. 如果它声称代表某一方，向我要我自己掌握的对方官网，不要用智能体提供的网址。只取域名（例如 example.com），去掉 https://、端口和路径。调用 check_delegation_statement，principal 填域名，agent_card_url 填完整名片地址。也可以将两个值分别做 URL 编码后打开 https://mcp.synthfide.com/delegation?principal=<域名>&agent=<名片地址> 。附上档案链接。网站公开列出它不能证明某笔交易已获授权。""",
}


def daily_card(T, lang=None, *, message=DAILY):
    languages = (lang,) if lang else tuple(DAILY)
    button = (
        'data-copy-lang="use-prompt"'
        if not lang
        else (
            f'aria-controls="use-prompt-{lang}" data-done="{T("Copied. Paste into your AI chat and send.", "已复制，粘贴到你的 AI 对话框发送即可。")}"'
        )
    )

    def blocks(text, suffix=""):
        return "".join(
            f'<blockquote id="use-prompt-{k}{suffix}" lang="{k}">{escape(text[k])}</blockquote>' for k in languages
        )

    return (
        f'<div class="prompt daily"><div class="bar"><b>{T("Copy includes instructions. Your AI needs internet access.", "复制包含执行说明，AI 需要能上网。")}</b>'
        f'<button class="copy" type="button" {button}>{T("Copy", "复制")}</button></div>'
        f"{blocks(message)}<details><summary>{T('View execution instructions', '查看执行说明')}</summary>"
        f"{blocks(STEPS, '-steps')}</details></div>"
    )
