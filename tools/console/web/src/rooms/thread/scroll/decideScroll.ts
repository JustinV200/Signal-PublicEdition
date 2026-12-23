// Where a thread's log goes when it is looked at (U42 plan, "Following the log"). Pure: settle
// measures and moves. "New" goes by place in the thread, never by a message's time.
import type { RowPlace } from "./measureRows";

/** Where a row brought into view lands, below the top: room for its run's sticky head. */
export const ROW_LEAD_PX = 64;

/** `row` brings a row into view; `hold` keeps one where it was, at its old place `at`. */
export type ScrollMove =
  | { to: "end" }
  | { to: "row"; hash: string }
  | { to: "hold"; hash: string; at: number }
  | { to: "stay" };

/** What happens to the pill's count. */
export type CountChange = "clear" | "keep" | { add: number } | { set: number };

export interface ScrollDecision {
  move: ScrollMove;
  newCount: CountChange;
}

export interface ScrollInput {
  isFirstFill: boolean;
  /** The row a first fill starts at (the first unread one); null for the end. */
  startAt: string | null;
  /** The reader is still where the end was, and unfolded nothing since. */
  isFollowing: boolean;
  hasEndMoved: boolean;
  /** The new end: the furthest the log scrolls. */
  end: number;
  /**
   * Below the last one held before, oldest first, with each row's place. `mine` here means you
   * typed it: not your agent's reply, nor a note about your Clear.
   */
  added: readonly { hash: string; at: number; mine: boolean }[];
  /** The first row in view at the last look that is still held, and its place then. */
  anchor: RowPlace | null;
  heldHashes: ReadonlySet<string>;
}

const END: ScrollDecision = { move: { to: "end" }, newCount: "clear" };

/** What to do with the log now that it shows `heldHashes`. */
export function decideScroll(input: ScrollInput): ScrollDecision {
  const { added, anchor, heldHashes, startAt, isFollowing } = input;
  if (input.isFirstFill) {
    if (startAt === null || !heldHashes.has(startAt)) return END;
    // The caller starts the count at the unread number if the end turns out not to be in view.
    return { move: { to: "row", hash: startAt }, newCount: "keep" };
  }
  if (added.length > 0 && (isFollowing || added.some((row) => row.mine))) {
    // It fits when the first new row is still in view at the end; else read from that row.
    if (added[0].at >= input.end) return END;
    return { move: { to: "row", hash: added[0].hash }, newCount: { set: added.length - 1 } };
  }
  if (isFollowing) {
    return { move: { to: input.hasEndMoved ? "end" : "stay" }, newCount: "keep" };
  }
  const move: ScrollMove =
    anchor !== null && heldHashes.has(anchor.hash)
      ? { to: "hold", hash: anchor.hash, at: anchor.at }
      : { to: "stay" };
  return { move, newCount: added.length > 0 ? { add: added.length } : "keep" };
}

/**
 * The rows that came since the log showed `previous`: those after the last one it still holds.
 * A late message that lands in the middle isn't one of them.
 */
export function addedRows<T extends { hash: string }>(
  previous: ReadonlySet<string>,
  rows: readonly T[],
): T[] {
  let last = rows.length - 1;
  while (last >= 0 && !previous.has(rows[last].hash)) last -= 1;
  return rows.slice(last + 1);
}
