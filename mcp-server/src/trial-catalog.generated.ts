// Generated from mcp-score/trials/tasks.json.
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
