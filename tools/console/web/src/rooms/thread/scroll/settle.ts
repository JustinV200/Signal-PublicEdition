// One look at the log: the only place that measures it, moves it and remembers it. The rule
// asks whether the reader is still where the end *was*, never whether they are at the end now,
// which can't tell a reader who left from an end that moved.
import type { MessageKind } from "../../../api/rooms";
import { ROW_LEAD_PX, addedRows, decideScroll } from "./decideScroll";
import type { CountChange, ScrollMove } from "./decideScroll";
import { endOf, openIn, placeOf, rowsFromView } from "./measureRows";
import type { RowPlace } from "./measureRows";

/** How close to the end still counts as at the end (sub-pixel slop, a wheel just starting). */
const END_SLACK_PX = 8;

/**
 * The kinds you type. A reply that ran on your PC and your Compact and Clear notes are `mine`
 * too, but shouldn't pull you to the end: a long reply is read from its start.
 */
const TYPED: readonly MessageKind[] = ["chat", "ask"];

export interface LogScrollOptions {
  /** The messages on screen, in the thread's order; null until the first good read. */
  messages: readonly { hash: string; mine: boolean; kind: MessageKind }[] | null;
  /** The first unread message, to start at; null for the end. */
  startAt: string | null;
  unread: number | null;
}

type Messages = NonNullable<LogScrollOptions["messages"]>;

/** The log as the last look left it. */
export interface LogState {
  end: number;
  /** The `scrollTop` it was left at. */
  top: number;
  hashes: ReadonlySet<string>;
  /** The first message in view and those after it. */
  rows: readonly RowPlace[];
  open: ReadonlySet<Element>;
}

/** The state of a log never looked at, so the next look is a first fill. */
export const newState = (): LogState => ({
  end: 0,
  top: 0,
  hashes: new Set(),
  rows: [],
  open: new Set(),
});

/** The new messages that have a row (an answer replaced by its skip has none). */
function placedArrivals(log: HTMLElement, held: ReadonlySet<string>, messages: Messages) {
  return addedRows(held, messages).flatMap((one) => {
    const at = placeOf(log, one.hash);
    return at === null ? [] : [{ hash: one.hash, at, mine: one.mine && TYPED.includes(one.kind) }];
  });
}

/** `leftAt` is the `scrollTop` the last look left. */
function moveTo(log: HTMLElement, move: ScrollMove, leftAt: number): void {
  if (move.to === "end") log.scrollTop = log.scrollHeight;
  if (move.to !== "row" && move.to !== "hold") return;
  const at = placeOf(log, move.hash);
  if (at === null) return;
  if (move.to === "row") log.scrollTop = at - ROW_LEAD_PX;
  else if (Math.abs(at - move.at) >= 1) {
    // By as much as the row moved, so a scroll not yet heard of isn't undone. If the browser
    // has already clamped them onto a shorter log, count from where they were, or the clamp
    // moves them a second time.
    const top = log.scrollTop;
    const isClamped = top < leftAt && top >= endOf(log) - 1;
    log.scrollTop = (isClamped ? leftAt : top) + at - move.at;
  }
}

/**
 * Moves the log to suit what changed since the last look, then stores how it is left in `state`.
 * A look with nothing changed writes nothing.
 *
 * @returns What happens to the pill's count.
 */
export function settle(
  log: HTMLElement,
  state: LogState,
  options: LogScrollOptions & { messages: Messages },
): CountChange {
  // A hidden page isn't followed. This comes first: reading `clientHeight` would make the
  // browser lay out and clamp `scrollTop` to an end we never stored.
  if (document.hidden) return "keep";
  if (log.clientHeight === 0) return "keep";
  const { messages, startAt, unread } = options;
  const end = endOf(log);
  const hashes = new Set(messages.map((one) => one.hash));
  const isFirstFill = state.hashes.size === 0;
  const hasUnfolded = [...openIn(log)].some((one) => !state.open.has(one));
  // A log that got shorter (or a box that grew) makes the browser clamp a scrolled-back reader
  // onto the new end. So someone who wasn't at the end follows only if they moved down.
  const top = log.scrollTop;
  const wasAtEnd = state.top >= state.end - END_SLACK_PX;
  const isFollowing =
    !hasUnfolded && (wasAtEnd || top > state.top) && top >= Math.min(state.end, end) - END_SLACK_PX;
  const { move, newCount } = decideScroll({
    isFirstFill,
    startAt,
    isFollowing,
    hasEndMoved: end !== state.end,
    end,
    added: isFirstFill ? [] : placedArrivals(log, state.hashes, messages),
    anchor:
      state.rows.find((row) => hashes.has(row.hash) && placeOf(log, row.hash) !== null) ?? null,
    heldHashes: hashes,
  });
  moveTo(log, move, state.top);
  Object.assign(state, {
    hashes,
    end: endOf(log),
    top: log.scrollTop,
    rows: rowsFromView(log),
    open: openIn(log),
  });
  if (log.scrollTop >= state.end - END_SLACK_PX) return "clear";
  // A first fill that stops short of the end starts the count at what is unread.
  return isFirstFill ? { set: unread ?? 0 } : newCount;
}
