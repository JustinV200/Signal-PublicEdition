// What an empty agent thread says. An empty thread is only what this PC holds, so it claims
// `no asks` only when this PC can be expected to hold them all. Part of rooms/agent.
import type { Iso, RoomHead } from "../../api/rooms";
import { EmptyState } from "../../empty";
import { saidWhen } from "../said";
import { liveFacts, writeBlock } from "../words/standingWords";

/** Whether older asks may still be on their way, or couldn't be checked for. */
function mayBeBehind(room: RoomHead): boolean {
  return (
    room.syncing ||
    !room.lastSynced ||
    room.unchecked.includes("syncing") ||
    room.unchecked.includes("lastSynced") ||
    !liveFacts(room.standing.state).presence
  );
}

export interface AgentEmptyProps {
  room: RoomHead;
  /** False when this PC's daemon has no room agent. */
  isBuilt: boolean;
  /** False where there is no box to ask with (the phone). */
  canAskBelow?: boolean;
  lastClear: Iso | null;
  now: number;
}

function words({ room, isBuilt, canAskBelow = true }: AgentEmptyProps) {
  if (!isBuilt || writeBlock(room.standing)) return { label: "No asks here", line: "" };
  if (mayBeBehind(room)) {
    return { label: "No asks here yet", line: "Older ones may not have reached this PC." };
  }
  const where = canAskBelow ? "Ask the room agent below. " : "";
  return { label: "No asks yet", line: `${where}Every member sees the ask and the reply.` };
}

export function AgentEmpty(props: AgentEmptyProps) {
  const { label, line } = words(props);
  const { lastClear, now } = props;
  return (
    <EmptyState label={label}>
      {line}
      {lastClear && (
        <div>Cleared {saidWhen(lastClear, now)}. The old thread is in log/archive/.</div>
      )}
    </EmptyState>
  );
}
