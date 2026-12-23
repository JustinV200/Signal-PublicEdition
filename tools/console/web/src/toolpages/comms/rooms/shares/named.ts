// What the Code tab and the waiting shares say about an answer that is still out, and about the
// one that came back: a result line always names its file or repo.
import type { RoomAction } from "../../../../rooms";
import { visiblePath } from "../../../../ui";

/** Why a button is off while another press is waiting for its answer. */
export const WAITING_WHY = "waiting for the last answer";

/** `action` with its result line led by `name`, which is someone's own text. */
export function named(action: RoomAction, name: string): RoomAction {
  const { outcome } = action;
  if (!outcome) return action;
  // Isolated, so a right-to-left name can't reorder the words after it.
  const words = `\u2068${visiblePath(name)}\u2069: ${outcome.words}`;
  return { ...action, outcome: { ...outcome, words } };
}
