/**
 * The site's MCP server identity, imported by both
 * site.config.ts (the connect panel) and worker/mcp.ts
 * (serverInfo at initialize), so the two never drift.
 * `name` is the stable ID; `title` is the display name.
 */
export const mcpServer = {
  name: "hrns",
  title: "hrns Docs MCP",
  endpoint: "https://hrns.qmu.co.jp/mcp",
};
