// One store for every open room, so the head, a tab's panel and its tab words share one read.
// It reads when something first subscribes, after a live event and after a resync, at most one
// read per room at a time. Nothing is saved to disk. No React here (useRoomReads.ts).
import { UnauthorizedError } from "../../api/client";
import type { RoomDetail, RoomEvent, RoomHead, RoomPartName, WorkingAsk } from "../../api/rooms";
import { applyPresence, partsFor } from "./eventRules";
import type { ReadName } from "./eventRules";
import { createLiveOverReads } from "./liveOverReads";
import { readErrorOf } from "./readError";
import type { ReadError } from "./readError";

/** An event waits this long for its neighbours. A pending timer isn't reset. */
const EVENT_DELAY_MS = 200;

export interface PartView<T> {
  data: T | null;
  /** `data` is kept when a later read fails. */
  error: ReadError | null;
}
export type PartName = Exclude<RoomPartName, "head">;
/** What a part holds when it could be read. */
export type PartData<P extends PartName> = Extract<
  NonNullable<RoomDetail[P]>,
  { ok: true }
>["data"];
export interface RoomSnapshot {
  head: PartView<RoomHead>;
  parts: { readonly [P in PartName]?: PartView<PartData<P>> };
  /** From the `agent` part each time it is read; `room.working` events replace it. */
  working: readonly WorkingAsk[];
  isSignedOut: boolean;
}
export interface RoomReadsDeps {
  getRoom(room: string, parts: readonly PartName[]): Promise<RoomDetail>;
  onEvent(listener: (event: RoomEvent) => void): () => void;
  onResync(listener: () => void): () => void;
}
export interface RoomReads {
  /** `part` null: only the head. */
  subscribe(room: string, part: PartName | null, listener: () => void): () => void;
  /** The same object until it changes. */
  snapshot(room: string): RoomSnapshot;
  /** No parts: the head and every subscribed part. */
  refresh(room: string, parts?: readonly PartName[]): void;
}

/** A part or head nobody has read. */
export const NOTHING_READ: PartView<never> = { data: null, error: null };
const EMPTY: RoomSnapshot = { head: NOTHING_READ, parts: {}, working: [], isSignedOut: false };

interface Entry {
  snapshot: RoomSnapshot;
  subscribers: Set<{ name: ReadName; listener: () => void }>;
  pending: Set<ReadName>;
  timer: ReturnType<typeof setTimeout> | null;
  isReading: boolean;
  live: ReturnType<typeof createLiveOverReads<RoomSnapshot>>;
}

function publish(entry: Entry, snapshot: RoomSnapshot): void {
  if (snapshot === entry.snapshot) return;
  entry.snapshot = snapshot;
  for (const { listener } of entry.subscribers) listener();
}

const subscribed = (entry: Entry) => new Set([...entry.subscribers].map(({ name }) => name));

/** The open parts with a failure or nothing read: any read takes them along, so none sticks. */
const unhealed = (entry: Entry) =>
  [...subscribed(entry)].filter((name) => {
    if (name === "head") return false;
    const view = entry.snapshot.parts[name];
    return !view || view.error !== null;
  });

/** The snapshot after a read that answered. */
function withReply(snapshot: RoomSnapshot, detail: RoomDetail, asked: readonly PartName[]) {
  const parts: Record<string, PartView<unknown>> = { ...snapshot.parts };
  for (const name of asked) {
    const result = detail[name];
    if (!result) continue;
    parts[name] = result.ok
      ? { data: result.data, error: null }
      : {
          data: parts[name]?.data ?? null,
          error: { ...result.error, code: result.error.code ?? "" },
        };
  }
  const agent = asked.includes("agent") ? detail.agent : undefined;
  const working = agent?.ok ? agent.data.asks : snapshot.working;
  return { ...snapshot, head: { data: detail.head, error: null }, parts, working };
}

/** The snapshot after a read that threw: the error on the head and every asked part. */
function withError(snapshot: RoomSnapshot, error: ReadError, asked: readonly PartName[]) {
  const parts: Record<string, PartView<unknown>> = { ...snapshot.parts };
  for (const name of asked) parts[name] = { data: parts[name]?.data ?? null, error };
  return { ...snapshot, head: { data: snapshot.head.data, error }, parts };
}

/** A new, empty store; the app keeps one (useRoomReads.ts). */
export function createRoomReads(deps: RoomReadsDeps): RoomReads {
  const rooms = new Map<string, Entry>();

  const entryOf = (room: string): Entry => {
    let entry = rooms.get(room);
    if (!entry) {
      entry = {
        snapshot: EMPTY,
        subscribers: new Set(),
        pending: new Set(),
        timer: null,
        isReading: false,
        live: createLiveOverReads(),
      };
      rooms.set(room, entry);
    }
    return entry;
  };

  /** The snapshot with no working asks, which a read already in flight can't bring back. */
  const dropWorking = (entry: Entry): RoomSnapshot => {
    const apply = (to: RoomSnapshot): RoomSnapshot => ({ ...to, working: [] });
    entry.live.note("working", apply);
    return apply(entry.snapshot);
  };

  /** Asks made before the timer fires, or while a read runs, go out as one read. */
  const ask = (room: string, names: readonly ReadName[], delay: number): void => {
    const entry = entryOf(room);
    for (const name of names) entry.pending.add(name);
    if (entry.isReading || entry.timer !== null || entry.pending.size === 0) return;
    entry.timer = setTimeout(() => void read(room, entry), delay);
  };

  const read = async (room: string, entry: Entry): Promise<void> => {
    entry.timer = null;
    for (const name of unhealed(entry)) entry.pending.add(name);
    const parts = [...entry.pending].filter((name): name is PartName => name !== "head");
    entry.pending.clear();
    entry.isReading = true;
    const overReply = entry.live.start();
    try {
      const detail = await deps.getRoom(room, parts);
      publish(entry, overReply(withReply(entry.snapshot, detail, parts)));
    } catch (error) {
      overReply(null);
      if (error instanceof UnauthorizedError) {
        // Stop reading until something subscribes again.
        entry.pending.clear();
        publish(entry, { ...entry.snapshot, isSignedOut: true });
      } else {
        publish(entry, withError(entry.snapshot, readErrorOf(error), parts));
      }
    } finally {
      entry.isReading = false;
      ask(room, [], 0);
    }
  };

  /** Applies an event's snapshot, now and again over a read already in flight. */
  const applyLive = (room: string, key: string, apply: (to: RoomSnapshot) => RoomSnapshot) => {
    const entry = rooms.get(room);
    if (!entry) return;
    entry.live.note(key, apply);
    publish(entry, apply(entry.snapshot));
  };

  const refresh = (room: string, parts?: readonly PartName[]): void => {
    const entry = entryOf(room);
    if (entry.snapshot.isSignedOut) return;
    ask(room, ["head", ...(parts ?? subscribed(entry))], 0);
  };

  deps.onResync(() => {
    for (const [room, entry] of rooms) {
      if (entry.subscribers.size === 0) continue;
      // The event that ended an ask may have been missed: the `agent` read brings it back.
      publish(entry, dropWorking(entry));
      refresh(room);
    }
  });

  deps.onEvent((event) => {
    if (event.type === "room.changed" && event.data.room === null) {
      // The list changed, or the daemon went or came back: any open room may be gone or back.
      for (const [room, entry] of rooms) {
        if (entry.subscribers.size === 0 || entry.snapshot.isSignedOut) continue;
        ask(room, ["head"], EVENT_DELAY_MS);
      }
    } else if (event.type === "room.changed") {
      const entry = rooms.get(event.data.room as string);
      if (!entry || entry.subscribers.size === 0 || entry.snapshot.isSignedOut) return;
      const open = subscribed(entry).add("head");
      const names = partsFor(event.data.parts).filter((name) => open.has(name));
      ask(event.data.room as string, names, EVENT_DELAY_MS);
    } else if (event.type === "room.presence") {
      const { room, members } = event.data;
      applyLive(room, "presence", (to) => applyPresence(to, members));
    } else if (event.type === "room.working") {
      const { room, asks } = event.data;
      applyLive(room, "working", (to) => ({ ...to, working: asks }));
    }
  });

  return {
    subscribe(room, part, listener) {
      const entry = entryOf(room);
      const name: ReadName = part ?? "head";
      const isFirst = !subscribed(entry).has(name);
      // Nobody was listening, so what was running may have ended unheard.
      if (entry.subscribers.size === 0) {
        entry.snapshot = dropWorking(entry);
        // "Gone" may be old news, and the head kept beside it a room you're no longer in.
        if (entry.snapshot.head.error?.code === "no_room") entry.snapshot = EMPTY;
      }
      const subscriber = { name, listener };
      entry.subscribers.add(subscriber);
      const wasSignedOut = entry.snapshot.isSignedOut;
      if (wasSignedOut) entry.snapshot = { ...entry.snapshot, isSignedOut: false };
      // Old data shows meanwhile.
      if (isFirst || wasSignedOut) ask(room, [name], 0);
      return () => void entry.subscribers.delete(subscriber);
    },
    snapshot: (room) => rooms.get(room)?.snapshot ?? EMPTY,
    refresh,
  };
}
