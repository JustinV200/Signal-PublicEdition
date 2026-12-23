// Why the room's box is off. A part still loading, or one whose read failed, is no reason:
// the daemon answers the send.
import type { AgentPart, ThreadName } from "../../../../../api/rooms";
import { NOT_BUILT_WORDS } from "../../../../../rooms";
import type { PartView } from "../../../../../rooms";

/** @returns the words, or null when something may be sent. */
export function offReason(
  blockedWhy: string | null,
  thread: ThreadName,
  agent: PartView<AgentPart>,
): string | null {
  if (blockedWhy) return blockedWhy;
  if (thread !== "agent") return null;
  if (agent.error?.code === "not_built") return NOT_BUILT_WORDS;
  return agent.data && !agent.data.enabled ? "The room agent is off here" : null;
}
