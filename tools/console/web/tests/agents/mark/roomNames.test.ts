// The room-name store: "gone" only from a whole list, anything that failed is "unknown", and
// the list is read once for however many agents show, at most once a minute.
import { describe, expect, it } from "vitest";
import { createRoomNames } from "../../../src/agents/mark/roomNames";
import { RequestError } from "../../../src/api/client";
import type { RoomsListing } from "../../../src/api/rooms";

const ROOM = "7f3a".repeat(16);

const listing = (over: object = {}) =>
  ({ rooms: [], dms: [], unchecked: [], ...over }) as unknown as RoomsListing;

/** A store whose reads play `replies` in order, on a clock the test moves. */
function harness(...replies: (RoomsListing | Error)[]) {
  const clock = { now: 0, reads: 0 };
  const store = createRoomNames({
    read: () => {
      const reply = replies[Math.min(clock.reads++, replies.length - 1)];
      return reply instanceof Error ? Promise.reject(reply) : Promise.resolve(reply);
    },
    now: () => clock.now,
  });
  const ask = async (at: number) => {
    clock.now = at;
    store.want();
    await new Promise((done) => setTimeout(done));
    return store.snapshot(ROOM);
  };
  return { clock, store, ask };
}

describe("createRoomNames", () => {
  it.each<[string, RoomsListing | Error, object]>([
    [
      "in the list",
      listing({ rooms: [{ id: ROOM, name: "Ops" }] }),
      { state: "found", name: "Ops" },
    ],
    [
      "a DM",
      listing({ dms: [{ id: ROOM, person: { name: "Sam", keyShort: "5B0D" }, older: [] }] }),
      { state: "found", name: "Sam" },
    ],
    ["not in a whole list", listing(), { state: "gone" }],
    ["not in a short list", listing({ unchecked: ["rooms"] }), { state: "unknown" }],
    ["behind a failed read", new Error("down"), { state: "unknown" }],
    ["behind the phone's 404", new RequestError("HTTP 404", null), { state: "unknown" }],
  ])("a room %s", async (_name, reply, lookup) => {
    const { store, ask } = harness(reply);
    expect(store.snapshot(ROOM)).toEqual({ state: "reading" });
    expect(await ask(0)).toEqual(lookup);
  });

  it("reads once for ten agents, then once a minute, after a failure too", async () => {
    const { clock, store, ask } = harness(new Error("down"), listing());
    for (let agent = 0; agent < 10; agent += 1) store.want();
    expect(clock.reads).toBe(1);
    // Let that read end, so only the minute holds the next one back.
    await ask(0);
    expect(await ask(59_999)).toEqual({ state: "unknown" });
    expect(clock.reads).toBe(1);
    expect(await ask(60_000)).toEqual({ state: "gone" });
    expect(clock.reads).toBe(2);
    expect(store.snapshot(ROOM)).toBe(store.snapshot(ROOM));
  });
});
