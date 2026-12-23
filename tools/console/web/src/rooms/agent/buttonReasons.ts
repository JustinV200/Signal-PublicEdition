// Why Compact and Clear are off, the first reason that applies, and what Clear asks before it
// happens. Pure; the composer uses both. The daemon decides who may; this only keeps the page
// from offering what it couldn't check. Part of rooms/agent.
import type { AgentPart, RoomHead } from "../../api/rooms";
import type { PartView } from "../live/roomReads";
import { NOT_BUILT_WORDS } from "../words/roomWords";

export interface ButtonFacts {
  /** Why nothing can be written here now; null when it can. */
  blockedWhy: string | null;
  ownerBlockedWhy: string | null;
  part: PartView<AgentPart>;
  canClear: boolean;
}

/** Null means the button is on. */
export interface ButtonReasons {
  compact: string | null;
  clear: string | null;
}

/**
 * The question before a Clear, the same in every mode today: it says only what the daemon does.
 * Takes the room so callers needn't change when what survives a Clear depends on it.
 */
export const clearQuestion: (room: RoomHead) => string = () =>
  "Clear the room agent for everyone? This can't be undone. The old thread is kept in " +
  "log/archive/ in the room folder. Asks still running stop without an answer, and the agent " +
  "no longer sees anything said before this, chat included.";

/** Why the agent part doesn't say there is an agent to act on; null when it does. */
function partReason({ data, error }: PartView<AgentPart>): string | null {
  if (error?.code === "not_built") return NOT_BUILT_WORDS;
  if (data) return null;
  return error ? "Couldn't check the room agent" : "Reading…";
}

export function buttonReasons(facts: ButtonFacts): ButtonReasons {
  const { blockedWhy, ownerBlockedWhy, part, canClear } = facts;
  const unread = blockedWhy ?? partReason(part);
  const off = part.data && !part.data.enabled ? "The room agent is off here" : null;
  return {
    compact: unread ?? off,
    clear:
      unread ??
      ownerBlockedWhy ??
      off ??
      (canClear ? null : "Only the owner, or a manager allowed to clear"),
  };
}
