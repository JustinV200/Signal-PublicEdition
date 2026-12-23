// How an approval card names the tool: `mcp__mail__send` reads `Mail: send`. Pure, and kept
// apart so the planned Needs you view can reuse it.

const MCP_TOOL = /^mcp__(.+?)__(.+)$/;

/** `mcp__<server>__<tool>` as `<Server>: <tool>` (`_` and `-` as spaces); any other name as it is. */
export function toolWords(tool: string): string {
  const match = MCP_TOOL.exec(tool);
  if (!match) return tool || "unknown";
  const server = match[1].replace(/[-_]/g, " ");
  return `${server.charAt(0).toUpperCase()}${server.slice(1)}: ${match[2].replace(/_/g, " ")}`;
}
