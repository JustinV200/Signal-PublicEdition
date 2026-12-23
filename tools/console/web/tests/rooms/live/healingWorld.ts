// The fake daemon and the random steps behind healing.test.ts. A seed replays exactly.
import { vi } from "vitest";
import { RequestError, UnauthorizedError } from "../../../src/api/client";
import type { RoomDetail, RoomEvent } from "../../../src/api/rooms";
import { createRoomReads } from "../../../src/rooms/live/roomReads";
import type { PartName } from "../../../src/rooms/live/roomReads";

const PARTS: PartName[] = ["files", "members", "agent", "settings"];

export function randomFrom(seed: number) {
  let state = seed * 2654435761;
  return (below: number) => {
    state = (Math.imul(state ^ (state >>> 15), 2246822519) + 1) >>> 0;
    return (state >>> 8) % below;
  };
}

/** One open room on a fake daemon; a broken rule is collected in `wrong`. */
export function createWorld(seed: number, random: (below: number) => number) {
  const log: string[] = [];
  /** Collected, not thrown: the store would swallow a throw from inside a read. */
  const wrong: string[] = [];
  const check = (holds: boolean, rule: string) => {
    if (!holds) wrong.push(`seed ${seed}, ${rule}: ${log.join(", ")}`);
  };

  const daemon = { isDown: false, isGone: false, isSignedOut: false, isHung: false };
  const broken = new Set<PartName>();
  const open = new Map<PartName, () => void>();
  /** Null while the whole room is closed. */
  let leave: (() => void) | null = null;
  /** Parts showing a failure when `Check again` was pressed, owed to the next read. */
  let owed: PartName[] = [];
  let reads = 0;
  let emit: (event: RoomEvent) => void = () => {};
  let resync = () => {};
  const failing = () => [...open.keys()].filter((name) => store.snapshot("r").parts[name]?.error);

  /** What a read launched now ends as. */
  function answer(asked: readonly PartName[]): Promise<RoomDetail> {
    const { isDown, isGone, isSignedOut, isHung } = daemon;
    daemon.isSignedOut = daemon.isHung = false; // Each happens to one read.
    const bad = new Set(broken);
    const atLaunch = [...open.keys()];
    const failure = () => {
      if (isHung) return new DOMException("timed out", "TimeoutError");
      if (isSignedOut) return new UnauthorizedError();
      if (isDown) return new RequestError("down", { code: "daemon_down" });
      return isGone ? new RequestError("no such room", { code: "no_room" }) : null;
    };
    return new Promise((resolve, reject) => {
      const end = () => {
        const error = failure();
        if (error) return reject(error);
        const parts = asked.map((name) => [
          name,
          bad.has(name)
            ? { ok: false, error: { error: "bad" } }
            : { ok: true, data: { asks: [], members: [], rows: [] } },
        ]);
        resolve({ head: { id: "r" }, ...Object.fromEntries(parts) } as RoomDetail);
        if (bad.size > 0) return;
        // The daemon answered: once the store has it, nothing open at launch is left failed.
        queueMicrotask(() =>
          queueMicrotask(() => {
            const { head, parts: held } = store.snapshot("r");
            const stuck = atLaunch.filter((name) => open.has(name) && held[name]?.error);
            check(!head.error && stuck.length === 0, `still failed: head ${stuck.join()}`);
          }),
        );
      };
      // A hung read ends at the limit useRoomReads.ts puts on it.
      setTimeout(end, isHung ? 30_000 : random(600));
    });
  }

  const store = createRoomReads({
    onEvent: (listener) => ((emit = listener), () => {}),
    onResync: (listener) => ((resync = listener), () => {}),
    getRoom: (_, asked) => {
      reads += 1;
      check(!store.snapshot("r").isSignedOut, "read while signed out");
      const isAsked = (name: PartName) => asked.includes(name) || !failing().includes(name);
      check(owed.every(isAsked), "a press left a failure unread");
      owed = [];
      return answer(asked);
    },
  });

  const openRoom = () => (leave ??= store.subscribe("r", null, () => {}));
  const closeRoom = () => {
    for (const close of open.values()) close();
    open.clear();
    leave?.();
    leave = null;
    owed = [];
  };
  const changed = (room: string | null, part: "list" | "head" | "files") =>
    emit({ type: "room.changed", data: { id: "e", room, parts: [part] } });
  const steps: Record<string, () => void> = {
    down: () => ((daemon.isDown = true), changed(null, "list")),
    up: () => ((daemon.isDown = false), changed(null, "list")),
    "back quietly": () => (daemon.isDown = false),
    "room removed": () => ((daemon.isGone = true), changed(null, "list")),
    "room back": () => ((daemon.isGone = false), changed(null, "list")),
    "sign out": () => (daemon.isSignedOut = true),
    "hang the next read": () => (daemon.isHung = true),
    resync: () => resync(),
    "break a part": () => broken.add(PARTS[random(PARTS.length)]),
    "fix the parts": () => broken.clear(),
    "list event": () => changed(null, "list"),
    "head event": () => changed("r", "head"),
    "files event": () => changed("r", "files"),
    "other room": () => changed("elsewhere", "head"),
    press: () => {
      owed = store.snapshot("r").isSignedOut ? [] : failing();
      store.refresh("r");
    },
    "open tab": () => {
      const name = PARTS[random(PARTS.length)];
      openRoom();
      if (!open.has(name)) {
        const close = store.subscribe("r", name, () => {});
        open.set(name, close);
      }
    },
    "close tab": () => {
      const name = [...open.keys()][random(open.size || 1)];
      open.get(name)?.();
      open.delete(name);
    },
    "close the room": closeRoom,
    "open the room": openRoom,
  };

  const settle = () => vi.advanceTimersByTimeAsync(70_000);

  /** All comes back; then `poke` must make a read that leaves nothing open failed or unread. */
  async function recover(poke: "resync" | "press" | "list event") {
    Object.assign(daemon, { isDown: false, isGone: false, isSignedOut: false, isHung: false });
    broken.clear();
    if (store.snapshot("r").isSignedOut) {
      const tabs = [...open.keys()];
      closeRoom();
      for (const name of tabs)
        open.set(
          name,
          store.subscribe("r", name, () => {}),
        );
    }
    openRoom();
    await settle();
    const before = reads;
    log.push(`all back, ${poke}`);
    steps[poke]();
    await settle();
    check(reads > before, "no read once all was back");
    const { head, parts } = store.snapshot("r");
    const isRead = (name: PartName) => Boolean(parts[name]?.data) && !parts[name]?.error;
    check(!head.error && [...open.keys()].every(isRead), "left failed or unread");
  }

  openRoom();
  return {
    names: Object.keys(steps),
    step: (name: string) => {
      log.push(name);
      steps[name]();
    },
    reads: () => reads,
    check,
    wrong,
    /** Lets what's in flight and queued end, a hung read included. */
    settle,
    recover,
  };
}
