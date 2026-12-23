// The list's state without React: the page's own reads and the frame's `seed`, which of the
// two shows, and the live unread patch.
import { UnauthorizedError } from "../../api/client";
import type { RoomsListing, Unread } from "../../api/rooms";
import type { PartError } from "../../api";
import { createLiveOverReads } from "./liveOverReads";
import { readErrorOf } from "./readError";

/** The provider holds its answer this long, so a seed this close to an own read is older. */
const PROVIDER_HOLD_MS = 5_000;

interface Stamped {
  at: number;
  listing: RoomsListing;
}

/** The newer of an own read and a seed, the seed losing while it may be the provider's held answer. */
export function pickListing(own: Stamped | null, seed: Stamped | null): RoomsListing | null {
  if (!own) return seed?.listing ?? null;
  if (!seed) return own.listing;
  return seed.at - own.at > PROVIDER_HOLD_MS ? seed.listing : own.listing;
}

const total = (unread: Unread | null) => (unread ? unread.chat + unread.agent : 0);

/** The listing with one room's or DM's unread count replaced, and the total with it. */
export function patchUnread(listing: RoomsListing, room: string, unread: Unread): RoomsListing {
  const old = [...listing.rooms, ...listing.dms].find((row) => row.id === room);
  if (!old) return listing;
  const patch = <T extends { id: string; unread: Unread | null }>(rows: T[]) =>
    rows.map((row) => (row.id === room ? { ...row, unread } : row));
  return {
    ...listing,
    rooms: patch(listing.rooms),
    dms: patch(listing.dms),
    unread: listing.unread - total(old.unread) + total(unread),
  };
}

export interface ListingState {
  listing: RoomsListing | null;
  /** Why the last own read failed; null once a good one, or a later seed, has landed. */
  error: PartError | null;
  /**
   * An own read has landed or failed, or a seed came that the screen didn't mount with. Until
   * then the rows, unread counts included, may be from before the screen was opened.
   */
  isFresh: boolean;
}

/**
 * One screen's list: `get` returns the same object until something changes. `mountSeed` is what
 * the screen mounted with.
 */
export function createListingHolder(
  now: () => number = Date.now,
  mountSeed: RoomsListing | null = null,
) {
  let isFresh = false;
  let own: Stamped | null = null;
  let seed: Stamped | null = null;
  let failed: { at: number; error: PartError } | null = null;
  let state: ListingState = { listing: null, error: null, isFresh };
  let started = 0;
  let landed = 0;
  const listeners = new Set<() => void>();
  const live = createLiveOverReads<RoomsListing>();

  const publish = () => {
    state = { listing: pickListing(own, seed), error: failed?.error ?? null, isFresh };
    for (const listener of listeners) listener();
  };

  return {
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    get: () => state,
    seed(listing: RoomsListing) {
      seed = { at: now(), listing };
      // Also what keeps a read that never answers from holding the screen back.
      if (listing !== mountSeed) isFresh = true;
      if (failed && seed.at - failed.at > PROVIDER_HOLD_MS) failed = null;
      publish();
    },
    /** Keeps the rows on a failure. @throws UnauthorizedError */
    async read(load: () => Promise<RoomsListing>) {
      const mine = ++started;
      let listing: RoomsListing | null = null;
      let error: unknown;
      const overReply = live.start();
      try {
        listing = await load();
      } catch (thrown) {
        error = thrown;
      }
      listing = overReply(listing);
      if (error instanceof UnauthorizedError) throw error;
      // A slow reply must not replace one asked for later.
      if (mine < landed) return;
      landed = mine;
      isFresh = true;
      if (listing) own = { at: now(), listing };
      failed = listing ? null : { at: now(), error: readErrorOf(error) };
      publish();
    },
    patch(room: string, unread: Unread) {
      live.note(`unread:${room}`, (listing) => patchUnread(listing, room, unread));
      if (own) own = { ...own, listing: patchUnread(own.listing, room, unread) };
      if (seed) seed = { ...seed, listing: patchUnread(seed.listing, room, unread) };
      publish();
    },
  };
}
