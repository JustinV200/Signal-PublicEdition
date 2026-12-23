// The page's own grey for a session command, from the shown agent's live state.
// The daemon's list is static per adapter and knows nothing of the agent's
// state, so /stop and /clear are greyed here; the server still decides on Send.
import type { AgentNode, CommandRow } from "../../../../api";

/** The reason a supported session command can't run right now; null when it can. */
export function liveStateReason(
  row: CommandRow,
  agent: AgentNode | null,
  label: string,
): string | null {
  if (row.kind !== "session") return null;
  const state = agent?.state;
  if (row.name === "stop") {
    if (agent?.waitsTurn) return `${label} is waiting for a turn, nothing to stop`;
    if (state === "idle") return `${label} is idle, nothing to stop`;
    if (!agent || state === "stopped" || state === "error") {
      return `${label} isn't running, nothing to stop`;
    }
  }
  if (
    row.name === "clear" &&
    (state === "working" || state === "awaiting_permission" || state === "asking")
  ) {
    return `${label} is working: stop it first`;
  }
  return null;
}
