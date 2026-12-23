// The two reads of a thread's newest messages (U42 plan 3.3). A replacing read keeps about as much
// as was held, so the oldest held rows can go when new ones came in (`Show earlier` brings them
// back). No state of its own: threadStore.ts decides which to run.
import type { RoomMessage, ThreadPage } from "../../../api/rooms";
import { mergeNewest, prependPage } from "./mergePages";
import type { Held } from "./mergePages";

/** One page: the newest `limit` messages older than `before`. */
export type GetPage = (before?: string, limit?: number) => Promise<ThreadPage>;

/** What a read came to: what to hold now, and the newest page for `seen` and `skipped`. */
export interface NewestRead {
  held: Held;
  newest: ThreadPage;
}

const NEWEST_LIMIT = 50;
/** The most the server gives in one page. */
const PAGE_LIMIT = 200;
/** A replacing read stops here; `Show earlier` brings back what lies further. */
const MAX_PAGES = 5;

/** The newest page joined onto what is held; null when they don't join. */
export async function readJoining(getPage: GetPage, held: Held): Promise<NewestRead | null> {
  const newest = await getPage(undefined, NEWEST_LIMIT);
  const joined = mergeNewest(held, newest);
  return joined && { held: joined, newest };
}

/**
 * Reads the thread again, so a withdrawn text goes: further pages until as many messages are read
 * as were held and one that was held has been met. Meeting one matters after a long sleep: with
 * more new messages than were held, stopping at the count would pass over some in silence.
 *
 * @param held What is on screen, or null before the first good read.
 */
export async function readReplacing(
  getPage: GetPage,
  held: readonly RoomMessage[] | null,
  firstLimit: number,
): Promise<NewestRead> {
  const known = new Set(held?.map((one) => one.hash));
  const meets = (page: ThreadPage) => page.messages.some((one) => known.has(one.hash));
  const limit =
    held === null ? firstLimit : Math.min(Math.max(held.length, NEWEST_LIMIT), PAGE_LIMIT);
  const newest = await getPage(undefined, limit);
  let read: Held = { messages: newest.messages, next: newest.next };
  let hasMet = known.size === 0 || meets(newest);
  for (let pages = 1; pages < MAX_PAGES && read.next !== null; pages += 1) {
    if (hasMet && read.messages.length >= known.size) break;
    const older = await getPage(read.next, PAGE_LIMIT);
    hasMet ||= meets(older);
    read = prependPage(read, older);
  }
  return { held: read, newest };
}
