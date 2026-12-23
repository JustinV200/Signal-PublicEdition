// One open thread: what is held of it, and what makes it read again (U42 plan 3.3). No React, so
// it runs under fake timers. Nothing is drawn from an event: only the daemon knows a message's
// place, so an event only says "read again". A new opening makes a new store.
import { UnauthorizedError } from "../../../api/client";
import type { RoomEvent, RoomMessage, SeenRow, ThreadName, ThreadPage } from "../../../api/rooms";
import { isPageVisible } from "../../../ui";
import { createLiveOverReads } from "../../live/liveOverReads";
import { readErrorOf } from "../../live/readError";
import type { ReadError } from "../../live/readError";
import { prependPage } from "./mergePages";
import { readJoining, readReplacing } from "./readPages";
import type { GetPage } from "./readPages";
import { createReadQueue } from "./readQueue";
import type { ReadAsk } from "./readQueue";

export interface ThreadView {
  /** Null until the first good read. Oldest first, in the server's order, never sorted here. */
  messages: readonly RoomMessage[] | null;
  next: string | null;
  skipped: number;
  seen: readonly SeenRow[];
  /** `seen` couldn't be read last time; the rows are the last ones known. */
  isSeenUnchecked: boolean;
  /** The last newest-page read failed; the messages stay. */
  error: ReadError | null;
  isEarlierPending: boolean;
  earlierError: ReadError | null;
  isSignedOut: boolean;
}

export interface ThreadDeps {
  getThread(
    room: string,
    thread: ThreadName,
    before?: string,
    limit?: number,
    signal?: AbortSignal,
  ): Promise<ThreadPage>;
  onEvent(listener: (event: RoomEvent) => void): () => void;
  onResync(listener: () => void): () => void;
}

export interface ThreadStore {
  subscribe(listener: () => void): () => void;
  /** The same object until it changes. */
  view(): ThreadView;
  /** A replacing read. */
  refresh(): void;
  /** Ignored while one is pending or `next` is null. */
  showEarlier(): void;
  close(): void;
}

/** A thread not read yet. */
export const NOT_READ: ThreadView = {
  messages: null,
  next: null,
  skipped: 0,
  seen: [],
  isSeenUnchecked: false,
  error: null,
  isEarlierPending: false,
  earlierError: null,
  isSignedOut: false,
};

/** How long after a thread's event its read goes out, so a burst makes one. */
const EVENT_DELAY_MS = 200;
const UNREAD_DELAY_MS = 1000;
/** `room.unread` reads in full at most this often. */
const UNREAD_GAP_MS = 10_000;
const RETRY_MS = 10_000;
/** Reads run one at a time, so one that never answers would stop the thread for good. */
const READ_LIMIT_MS = 30_000;

type Seen = Pick<ThreadView, "seen" | "isSeenUnchecked">;

/** Opens `thread` of `room` and reads it; call `close` when it leaves the screen. */
// Over 40 lines on purpose: one closure, whose functions all share the store's state.
export function createThread(
  at: { room: string; thread: ThreadName; firstLimit: number },
  deps: ThreadDeps,
): ThreadStore {
  let view = NOT_READ;
  let isClosed = false;
  let unreadReadAt = -Infinity;
  const listeners = new Set<() => void>();
  const live = createLiveOverReads<Seen>();
  const queue = createReadQueue(run);
  const getPage: GetPage = (before, limit) =>
    deps.getThread(at.room, at.thread, before, limit, AbortSignal.timeout(READ_LIMIT_MS));

  function set(patch: Partial<ThreadView>): void {
    if (isClosed) return;
    view = { ...view, ...patch };
    listeners.forEach((listener) => listener());
  }

  /** True for a 401, which ends all reading. */
  function signsOut(error: unknown): boolean {
    if (!(error instanceof UnauthorizedError)) return false;
    queue.close();
    set({ isSignedOut: true, isEarlierPending: false });
    return true;
  }

  /** What a page says about `seen`; unchecked keeps the rows already known. */
  const seenOf = (page: ThreadPage): Seen =>
    page.unchecked.includes("seen")
      ? { seen: view.seen, isSeenUnchecked: true }
      : { seen: page.seen, isSeenUnchecked: false };

  async function readNewest(ask: ReadAsk): Promise<void> {
    const { messages, next } = view;
    const settle = live.start();
    try {
      // After a failure the next read is a full one: it may owe a withdrawal.
      const read =
        ask === "join" && messages && !view.error
          ? await readJoining(getPage, { messages, next })
          : await readReplacing(getPage, messages, at.firstLimit);
      if (!read) {
        settle(null);
        queue.now("replace");
        return;
      }
      queue.cancel("retry");
      const { skipped } = read.newest;
      set({ ...read.held, skipped, error: null, ...settle(seenOf(read.newest)) });
    } catch (error) {
      settle(null);
      if (signsOut(error)) return;
      set({ error: readErrorOf(error) });
      queue.later("retry", RETRY_MS, "replace", isPageVisible);
    }
  }

  async function readEarlier(): Promise<void> {
    // Read now, not at the click: a read before this one may have moved the cursor.
    const { messages, next } = view;
    if (!messages || next === null) return set({ isEarlierPending: false });
    try {
      const held = prependPage({ messages, next }, await getPage(next));
      set({ ...held, isEarlierPending: false });
    } catch (error) {
      if (!signsOut(error)) set({ isEarlierPending: false, earlierError: readErrorOf(error) });
    }
  }

  function run(ask: ReadAsk): Promise<void> {
    return ask === "earlier" ? readEarlier() : readNewest(ask);
  }

  function unreadRose(): void {
    const ms = Math.max(UNREAD_DELAY_MS, unreadReadAt + UNREAD_GAP_MS - performance.now());
    if (queue.later("unread", ms, "replace")) unreadReadAt = performance.now() + ms;
  }

  function hear(event: RoomEvent): void {
    if (isClosed || event.data.room !== at.room) return;
    if (event.type === `room.${at.thread}`) {
      queue.later("join", EVENT_DELAY_MS, "join");
    } else if (event.type === "room.changed") {
      if (event.data.parts.includes("thread")) queue.later("changed", EVENT_DELAY_MS, "replace");
    } else if (event.type === "room.unread") {
      // A late message may sort out of the newest page, so only a full read finds it.
      if (event.data.unread[at.thread] > 0) unreadRose();
    } else if (event.type === "room.receipt" && event.data.thread === at.thread) {
      const patch = { seen: event.data.seen, isSeenUnchecked: false };
      live.note("seen", () => patch);
      set(patch);
    }
  }

  const stopEvents = deps.onEvent(hear);
  const stopResync = deps.onResync(() => queue.now("replace"));
  queue.now("replace");

  return {
    subscribe(listener) {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    view: () => view,
    refresh: () => queue.now("replace"),
    showEarlier() {
      if (view.isEarlierPending || view.next === null || view.isSignedOut) return;
      set({ isEarlierPending: true, earlierError: null });
      queue.now("earlier");
    },
    close() {
      isClosed = true;
      queue.close();
      stopEvents();
      stopResync();
      listeners.clear();
    },
  };
}
