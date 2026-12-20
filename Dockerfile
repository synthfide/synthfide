# Synthfide MCP server (stdio). Used by Glama and anyone who prefers Docker over npx.
FROM node:22-slim
WORKDIR /app/mcp-server
COPY mcp-server/package.json mcp-server/package-lock.json ./
RUN npm ci --ignore-scripts
COPY mcp-server/tsconfig.json ./
COPY mcp-score/trials/tasks.json ../mcp-score/trials/tasks.json
COPY mcp-score/wording.json ../mcp-score/wording.json
COPY mcp-server/scripts/trial-catalog.mjs ./scripts/
COPY mcp-server/src ./src
RUN npm run build && npm prune --omit=dev
# Read-only. No keys or environment variables needed.
ENV NODE_ENV=production
CMD ["node", "dist/index.js"]
