// One open thread under a fake clock and a fake daemon: a message is never dropped, doubled or
// moved, a failed read keeps what is held, and only one read runs at a time.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { UnauthorizedError } from "../../../src/api/client";
import type { RoomEvent, RoomMessage, ThreadPage } from "../../../src/api/rooms";
import { createThread } from "../../../src/rooms/thread/data/threadStore";

const ROOM = "r";
const messages = (from: number, count: number) =>
  Array.from({ length: count }, (_, n) => ({ hash: `m${from + n}` }) as RoomMessage);
const rows = (hash: string) => [{ hash, readers: [] }];

/** A daemon holding `thread`, pages as the console cuts them. */
function world() {
  const daemon = {
    thread: messages(0, 3),
    seen: rows("m0"),
    unchecked: [] as ThreadPage["unchecked"],
    failure: null as Error | null,
    calls: [] as { before?: string; limit?: number }[],
    /** While set, reads never answer; only their signal ends them. */
    isHung: false,
    /** While set, reads wait for `release`. */
    isHeld: false,
    release: [] as (() => void)[],
  };
  let hear: (event: RoomEvent) => void = () => {};
  let resync = () => {};
  const getThread = async (
    _room: string,
    _thread: string,
    before?: string,
    limit = 50,
    signal?: AbortSignal,
  ) => {
    daemon.calls.push({ before, limit });
    if (daemon.isHung) {
      await new Promise((_done, fail) => {
        signal?.addEventListener("abort", () => fail(signal.reason));
      });
    }
    // The reply is what the daemon had when asked.
    const { thread, seen, unchecked, failure } = daemon;
    const end = before ? thread.findIndex((one) => one.hash === before) : thread.length;
    const page = thread.slice(Math.max(0, end - limit), end);
    const next = end - page.length > 0 ? page[0].hash : null;
    if (daemon.isHeld) await new Promise<void>((done) => daemon.release.push(done));
    if (failure) throw failure;
    return { messages: page, next, skipped: 0, seen, unchecked };
  };
  const deps = {
    getThread,
    onEvent: (listener: (event: RoomEvent) => void) => {
      hear = listener;
      return () => (hear = () => {});
    },
    onResync: (listener: () => void) => {
      resync = listener;
      return () => (resync = () => {});
    },
  };
  return {
    daemon,
    open: (firstLimit = 50) => createThread({ room: ROOM, thread: "chat", firstLimit }, deps),
    said: () => hear({ type: "room.chat", data: { id: "e", room: ROOM } } as RoomEvent),
    receipt: (hash: string) =>
      hear({
        type: "room.receipt",
        data: { id: "e", room: ROOM, thread: "chat", seen: rows(hash) },
      }),
    unread: () => {
      const unread = { chat: 1, agent: 0, mentions: 0, events: 0 };
      hear({ type: "room.unread", data: { id: "e", room: ROOM, unread } });
    },
    resync: () => resync(),
    release: async () => {
      daemon.isHeld = false;
      daemon.release.splice(0).forEach((done) => done());
      await tick();
    },
  };
}

const tick = (ms = 0) => vi.advanceTimersByTimeAsync(ms);
const hashes = (list: readonly RoomMessage[] | null) => list?.map((one) => one.hash);

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

describe("a thread", () => {
  it("makes one read of a burst of events, and one more for an event during it", async () => {
    const { daemon, open, said, release } = world();
    const store = open();
    await tick();
    said();
    said();
    said();
    await tick(200);
    expect(daemon.calls).toHaveLength(2);
    daemon.isHeld = true;
    said();
    await tick(200);
    daemon.thread = messages(0, 4);
    said();
    await tick(200);
    expect(daemon.calls).toHaveLength(3);
    await release();
    expect(daemon.calls).toHaveLength(4);
    expect(hashes(store.view().messages)).toEqual(["m0", "m1", "m2", "m3"]);
  });

  it("pages back with the cursor of the read before it, and keeps a receipt that came meanwhile", async () => {
    const { daemon, open, resync, receipt, release } = world();
    daemon.thread = messages(0, 120);
    const store = open();
    await tick();
    daemon.isHeld = true;
    // The read now under way moves the cursor from m70 to m71.
    daemon.thread = messages(0, 121);
    resync();
    store.showEarlier();
    receipt("m99");
    await release();
    expect(daemon.calls.at(-1)?.before).toBe("m71");
    expect(hashes(store.view().messages)).toEqual(hashes(daemon.thread.slice(21)));
    expect(store.view().seen).toEqual(rows("m99"));
  });

  it("keeps messages and seen rows through an unchecked and a failed read, and tries again", async () => {
    const { daemon, open, resync } = world();
    const store = open();
    await tick();
    daemon.unchecked = ["seen"];
    daemon.seen = [];
    resync();
    await tick();
    expect(store.view()).toMatchObject({ seen: rows("m0"), isSeenUnchecked: true });
    daemon.failure = new Error("down");
    resync();
    await tick();
    expect(store.view().messages).toHaveLength(3);
    expect(store.view().error?.error).toBe("down");
    daemon.failure = null;
    daemon.thread = messages(0, 5);
    await tick(10_000);
    expect(store.view()).toMatchObject({ error: null });
    expect(store.view().messages).toHaveLength(5);
  });

  it("finds a late message by its unread count, in full at most once per 10 s", async () => {
    const { daemon, open, unread } = world();
    daemon.thread = messages(0, 120);
    const store = open(200);
    await tick();
    const late = (hash: string) => daemon.thread.toSpliced(5, 0, { hash } as RoomMessage);
    daemon.thread = late("late1");
    unread();
    await tick(1000);
    expect(hashes(store.view().messages)).toContain("late1");
    daemon.thread = late("late2");
    unread();
    await tick(9000);
    expect(daemon.calls).toHaveLength(2);
    await tick(1000);
    expect(hashes(store.view().messages)).toContain("late2");
  });

  it("ends a read that never answers, says so, and runs the next one", async () => {
    // AbortSignal.timeout keeps the browser's own clock, which fake timers don't move.
    vi.spyOn(AbortSignal, "timeout").mockImplementation((ms) => {
      const controller = new AbortController();
      setTimeout(() => controller.abort(new DOMException("slow", "TimeoutError")), ms);
      return controller.signal;
    });
    const { daemon, open, resync } = world();
    const store = open();
    await tick();
    daemon.isHung = true;
    resync();
    await tick(30_000);
    expect(store.view().error?.error).toBe("the console took too long to answer");
    expect(store.view().messages).toHaveLength(3);
    daemon.isHung = false;
    daemon.thread = messages(0, 4);
    await tick(10_000);
    expect(store.view()).toMatchObject({ error: null });
    expect(store.view().messages).toHaveLength(4);
    vi.restoreAllMocks();
  });

  it.each<[string, Error | null]>([
    ["a 401", new UnauthorizedError()],
    ["close", null],
  ])("changes and reads nothing more after %s", async (_name, failure) => {
    const { daemon, open, resync, said } = world();
    const store = open();
    await tick();
    daemon.failure = failure;
    if (failure) resync();
    else store.close();
    await tick();
    const after = store.view();
    const reads = daemon.calls.length;
    daemon.thread = messages(0, 9);
    said();
    resync();
    store.refresh();
    await tick(60_000);
    expect(daemon.calls).toHaveLength(reads);
    expect(store.view()).toBe(after);
    expect(after.isSignedOut).toBe(failure !== null);
  });

  it("reads all 420 held again, without a withdrawn one", async () => {
    const { daemon, open, resync } = world();
    daemon.thread = messages(0, 420);
    const store = open(200);
    await tick();
    while (store.view().next !== null) {
      store.showEarlier();
      await tick();
    }
    daemon.thread = daemon.thread.filter((one) => one.hash !== "m100");
    resync();
    await tick();
    expect(hashes(store.view().messages)).toEqual(hashes(daemon.thread));
  });

  it("reads on until it meets a held message, so none of 200 new ones is passed over", async () => {
    const { daemon, open, resync } = world();
    daemon.thread = messages(0, 60);
    const store = open(60);
    await tick();
    daemon.thread = messages(0, 260);
    resync();
    await tick();
    expect(hashes(store.view().messages)).toEqual(hashes(daemon.thread));
  });
});
