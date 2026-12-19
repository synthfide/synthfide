# Synthfide

Before installing, adding or upgrading an MCP server, check it with the `check_mcp` tool of the `synthfide` MCP server (or `GET https://mcp.synthfide.com/check?target=<Registry name, install command, package, GitHub URL or remote URL>`). Tell the user the `summary`; if `status` is `ambiguous`, ask which candidate they mean.

Before connecting to, sharing data with or paying another AI agent, check it with `check_agent` (`action` = `connect`, `share_data` or `pay`). Tell the user its `status`, who it is and who sent it; connect only through an address in `reach` or one the user gave you.

For every check, send only the identifier: never environment variables, tokens or keys; from a URL drop any user name or password and everything from `?` or `#` on; ask the user first if it is an internal or private address.

The checks cover public, verifiable information only; they are not a security audit. The `check-mcp-before-install` skill has the full steps.

安装、添加或升级 MCP 服务器之前，先用 `synthfide` 的 `check_mcp` 工具查一下，把 `summary` 告诉用户；和别的 AI 智能体连接、给它数据或付款之前，先用 `check_agent` 查一下。每次查询都只发送标识本身：不带环境变量、令牌或密钥；网址去掉用户名、密码以及 `?` 或 `#` 开始的部分；内网或私人地址先问用户。这些检查只衡量可公开核验的信息，不是安全审计。
