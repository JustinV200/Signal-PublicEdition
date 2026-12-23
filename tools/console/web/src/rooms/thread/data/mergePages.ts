// Joins a page of a thread onto what is held, by hash and place, never by time (U42 plan 3.3):
// a message's time can change or lie, its place is the daemon's.
import type { RoomMessage, ThreadPage } from "../../../api/rooms";

/** The part of a thread the page holds. */
export interface Held {
  /** Oldest first, in the server's order. */
  messages: readonly RoomMessage[];
  /** The `before` for older ones; null at the start of the thread. */
  next: string | null;
}

const hashesOf = (messages: readonly RoomMessage[]) => new Set(messages.map((one) => one.hash));

/**
 * The newest page joined onto what is held: what is held before the page's first message stays,
 * and the page replaces the rest. A page with no `next` reaches the start of the thread, so it
 * is the whole thread and nothing else held stays: a withdrawn line must not.
 *
 * @returns null when they don't join, or a line held after the page's first one is gone (it was
 *   withdrawn or it moved): read the thread in full.
 */
export function mergeNewest(held: Held, page: ThreadPage): Held | null {
  if (page.next === null) return { messages: page.messages, next: null };
  const fromPage = hashesOf(page.messages);
  const first = page.messages[0]?.hash;
  const at = held.messages.findIndex((one) => one.hash === first);
  if (at < 0 || held.messages.slice(at).some((one) => !fromPage.has(one.hash))) return null;
  // A message that moved later may still be held before the page's first one.
  const before = held.messages.slice(0, at).filter((one) => !fromPage.has(one.hash));
  return { messages: [...before, ...page.messages], next: held.next };
}

/** An older page put before what is held; a message already held isn't added again. */
export function prependPage(held: Held, page: ThreadPage): Held {
  const known = hashesOf(held.messages);
  const older = page.messages.filter((one) => !known.has(one.hash));
  return { messages: [...older, ...held.messages], next: page.next };
}
