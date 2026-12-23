// Which list shows (own read against the frame's seed) and the live unread patch.
import { describe, expect, it } from "vitest";
import type { RoomsListing } from "../../../src/api/rooms";
import { createListingHolder, patchUnread, pickListing } from "../../../src/rooms/live/listing";

const unread = (chat: number) => ({ chat, agent: 0, mentions: 0, events: 0 });
const listing = (chat: number) =>
  ({
    rooms: [{ id: "r", unread: unread(chat) }],
    dms: [],
    unread: chat,
  }) as unknown as RoomsListing;

describe("the rooms list", () => {
  it.each([
    [4_000, 1],
    [6_000, 2],
    [-1_000, 1],
  ])("a seed %i ms after an own read shows listing %i", (gap, shown) => {
    const picked = pickListing(
      { at: 10_000, listing: listing(1) },
      { at: 10_000 + gap, listing: listing(2) },
    );
    expect(picked?.unread).toBe(shown);
  });

  it("patches a row's unread and the total with it", () => {
    const patched = patchUnread({ ...listing(2), unread: 7 }, "r", unread(5));
    expect(patched.rooms[0].unread).toEqual(unread(5));
    expect(patched.unread).toBe(10);
  });

  const old = listing(0);
  type Holder = ReturnType<typeof createListingHolder>;

  it.each<[string, (holder: Holder) => unknown, boolean]>([
    ["the seed it mounted with", (holder) => holder.seed(old), false],
    ["its own read", (holder) => holder.read(async () => listing(12)), true],
    ["a failed own read", (holder) => holder.read(() => Promise.reject(new Error("down"))), true],
    ["a later seed", (holder) => holder.seed(listing(12)), true],
  ])("is fresh, or not, after %s", async (_name, act, isFresh) => {
    const holder = createListingHolder(Date.now, old);
    holder.seed(old);
    await act(holder);
    expect(holder.get().isFresh).toBe(isFresh);
  });

  it("keeps an unread that arrives during a read over that read's reply", async () => {
    const holder = createListingHolder();
    let finish: (value: RoomsListing) => void = () => {};
    const reading = holder.read(() => new Promise((resolve) => (finish = resolve)));
    holder.patch("r", unread(5));
    finish(listing(1));
    await reading;
    expect(holder.get().listing?.rooms[0].unread).toEqual(unread(5));
  });

  it("keeps the rows when a read fails, and a slow reply never replaces a later one", async () => {
    const holder = createListingHolder();
    let finish: (value: RoomsListing) => void = () => {};
    const slow = holder.read(() => new Promise((resolve) => (finish = resolve)));
    await holder.read(async () => listing(2));
    finish(listing(1));
    await slow;
    expect(holder.get().listing?.unread).toBe(2);
    await holder.read(() => Promise.reject(new Error("down")));
    expect(holder.get().listing?.unread).toBe(2);
    expect(holder.get().error?.error).toBe("down");
  });
});
