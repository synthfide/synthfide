# Synthfide MCP server (stdio). Used by Glama and anyone who prefers Docker over npx.
FROM node:22-slim
WORKDIR /app
COPY mcp-server/package.json mcp-server/package-lock.json ./
RUN npm ci --ignore-scripts
COPY mcp-server/tsconfig.json ./
COPY mcp-server/src ./src
RUN npm run build && npm prune --omit=dev
# Read-only. No keys or environment variables needed.
ENV NODE_ENV=production
CMD ["node", "dist/index.js"]
