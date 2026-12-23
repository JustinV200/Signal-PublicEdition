// Where the `3 new` line goes (U42 plan 3.4). By place in the thread, never by time.
import type { RoomMessage } from "../../../api/rooms";

export interface Divider {
  /** The hash of the message the line stands before. */
  before: string;
  words: string;
}

/**
 * The line for `unread` messages, counting back over those that aren't yours and have text.
 *
 * @param hasMore Older messages aren't held, so fewer found means the rest are further up.
 * @returns null when nothing is unread, or none of it is held.
 */
export function unreadDivider(
  messages: readonly RoomMessage[],
  unread: number | null,
  hasMore: boolean,
): Divider | null {
  if (!unread || unread < 1 || messages.length === 0) return null;
  let found = 0;
  let first: string | null = null;
  for (let at = messages.length - 1; at >= 0 && found < unread; at -= 1) {
    const { mine, text, hash } = messages[at];
    if (mine || !text) continue;
    found += 1;
    first = hash;
  }
  if (found < unread && hasMore) {
    return { before: messages[0].hash, words: `${unread} new, from further up` };
  }
  return first === null ? null : { before: first, words: `${found} new` };
}
