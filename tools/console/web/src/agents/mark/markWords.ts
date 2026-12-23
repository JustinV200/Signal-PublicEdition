// The words for the room mark (U49 P1), pure so they're tested without a page. Every line starts
// with `!`, so no state is told by colour, and none of them holds a room's name: names are drawn
// on their own labelled line (MarkBlock).
import { mayHoldRoomText } from "../../api";
import type { AgentNode, RoomMark } from "../../api";
import { formatDayClock } from "../../time";

const UNSURE = "! Marked, or Signal can't tell";
const UNKNOWN_HISTORY = "! Signal can't tell what this conversation has read";
const CARD_NOTE = "! Answer this here or on the phone. Main can't pass on your yes for this agent.";
const FOR_GOOD = "This is for good.";
const MAIN_SPREADS = "Every manager Main starts gets the mark too.";

/** When the mark was made, as `today 14:02`; null when there is no readable time. */
export function markTime(at: string | null, now: number): string | null {
  // The daemon's local time has a space; the T makes every browser read it as local time.
  const local = at?.replace(" ", "T");
  return local && Number.isFinite(Date.parse(local)) ? formatDayClock(local, now) : null;
}

/** The short line of a tree or task row; null only for an unmarked agent. */
export function markLine(mark: RoomMark, now: number): string | null {
  if (mark.state === "unmarked") return null;
  if (mark.state === "unsure") return UNSURE;
  if (mark.state === "unknown_history") return UNKNOWN_HISTORY;
  const by = mark.cause === "agent" ? " by another agent" : "";
  const time = markTime(mark.at, now);
  return `! Given room text${by}${time ? ` · ${time}` : ""}`;
}

/** The full block's sentences: the first line, then what follows the facts. */
export function blockWords(
  mark: Exclude<RoomMark, { state: "unmarked" }>,
  isMain: boolean,
): { first: string; after: string[] } {
  const spreads = isMain ? [MAIN_SPREADS] : [];
  if (mark.state === "unsure") {
    const why = "The sessions daemon didn't say clearly, so treat it as marked.";
    return { first: `${UNSURE}. ${why}`, after: spreads };
  }
  if (mark.state === "unknown_history") {
    // This mark doesn't spread, so main gets no extra line.
    const why = "It may have read room text, so it can't control the desktop.";
    return { first: `${UNKNOWN_HISTORY}.`, after: [why, FOR_GOOD] };
  }
  const why = "Anyone in that room could have written it, so this agent can't control the desktop.";
  return {
    first: "! This agent has been given text from a room.",
    after: [why, FOR_GOOD, ...spreads],
  };
}

/** The line on an approval or question card; an asker that isn't in the tree gets it too. */
export function cardNote(node: AgentNode | null): string | null {
  return node === null || mayHoldRoomText(node.mark) ? CARD_NOTE : null;
}
