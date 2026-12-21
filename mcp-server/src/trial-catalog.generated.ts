// Generated from mcp-score/trials/tasks.json and mcp-score/wording.json.
export default {
  "com.microsoft/microsoft-learn-mcp": {
    "endpoint": "https://learn.microsoft.com/api/mcp",
    "tool": "microsoft_docs_fetch",
    "tasks": [
      {
        "id": "learn-build",
        "en": "Find the command that builds a project and its dependencies.",
        "zh": "找出构建项目及其依赖项的命令。",
        "input": {
          "url": "https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-build"
        },
        "contains_all": [
          "dotnet build",
          "all of its dependencies"
        ]
      },
      {
        "id": "learn-test",
        "en": "Find the command for running tests and the name VSTest.",
        "zh": "查找运行测试的命令和文中提到的 VSTest。",
        "input": {
          "url": "https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-test"
        },
        "contains_all": [
          "dotnet test",
          "VSTest"
        ]
      }
    ]
  },
  "com.cloudflare.mcp/mcp": {
    "endpoint": "https://docs.mcp.cloudflare.com/mcp",
    "tool": "search_cloudflare_documentation",
    "tasks": [
      {
        "id": "cloudflare-r2",
        "en": "Find the main documentation page for R2 storage.",
        "zh": "找到 R2 存储服务的官方文档首页。",
        "input": {
          "query": "Cloudflare R2 object storage"
        },
        "contains_all": [
          "<url>https://developers.cloudflare.com/r2/</url>"
        ]
      },
      {
        "id": "cloudflare-d1",
        "en": "Find the main documentation page for the D1 database.",
        "zh": "找到 D1 数据库的官方文档首页。",
        "input": {
          "query": "Cloudflare D1 serverless SQL database"
        },
        "contains_all": [
          "<url>https://developers.cloudflare.com/d1/</url>"
        ]
      }
    ]
  },
  "dev.svelte/mcp": {
    "endpoint": "https://mcp.svelte.dev/mcp",
    "tool": "get-documentation",
    "tasks": [
      {
        "id": "svelte-state",
        "en": "Find the example that starts a counter at zero.",
        "zh": "找到让计数从零开始的示例。",
        "input": {
          "section": "svelte/$state"
        },
        "contains_all": [
          "let count = $state(0)"
        ]
      },
      {
        "id": "svelte-double",
        "en": "Find the example that doubles the count.",
        "zh": "找到将计数翻倍的示例。",
        "input": {
          "section": "svelte/$derived"
        },
        "contains_all": [
          "let doubled = $derived(count * 2)"
        ]
      }
    ]
  }
};
export const wording = {
  "missing": {
    "namespace": [
      "Publisher not listed for this tool in the official MCP list",
      "官方 MCP 名录里没找到这个工具的发布者"
    ],
    "source_link": [
      "No public link to the code or homepage found",
      "没找到公开的源码或主页链接"
    ],
    "ownership": [
      "Could not confirm that the code belongs to the publisher",
      "没能确认源码属于发布者"
    ],
    "docs": [
      "No clear instructions for using the tool found",
      "没找到清楚的使用说明"
    ],
    "license": [
      "No license found",
      "没找到许可证"
    ],
    "versions": [
      "No public version history found",
      "没找到公开的版本记录"
    ],
    "security": [
      "No way to report security issues found",
      "没找到报告安全问题的方式"
    ],
    "distribution": [
      "Could not confirm a published package or a secure web address",
      "没能确认有已发布的安装包或安全的连接地址"
    ],
    "version_match": [
      "Could not confirm that the listed version was published",
      "没能确认所列版本已经发布"
    ],
    "setup": [
      "No install or connection steps found",
      "没找到安装或连接步骤"
    ],
    "active": [
      "The listing is inactive or the code has been archived",
      "登记状态不是活跃，或代码已归档"
    ],
    "recent": [
      "No updates found in the last six months",
      "没找到最近半年的更新记录"
    ]
  },
  "waiting": [
    "In the public exercise list; first results are not out yet",
    "在公开练习名单里，首次结果还没出来"
  ],
  "unconfirmed": [
    "Public exercise results could not be confirmed right now",
    "暂时无法确认公开练习结果"
  ],
  "listingUnknown": [
    "Could not confirm whether the tool is listed",
    "没能确认工具是否在清单里"
  ],
  "noResults": [
    "there are no public exercise results for actual tool calls yet",
    "实际调用还没有公开练习结果"
  ],
  "outcomes": {
    "passed": [
      "passed",
      "通过"
    ],
    "wrong_answer": [
      "did not include all the required phrases",
      "回答没包含全部指定原文"
    ],
    "use_failed": [
      "had a failed tool call",
      "调用失败"
    ],
    "connection_failed": [
      "had no tool call because the connection failed",
      "连接失败，没有调用"
    ],
    "skipped": [
      "had no tool call",
      "没有调用"
    ],
    "missing": [
      "was not verified",
      "未验证"
    ]
  }
};
