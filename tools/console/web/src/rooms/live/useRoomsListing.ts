// The rooms list for a screen. The desktop passes the frame's polled data as `seed`, so there
// is no second poll; the phone passes `pollMs`. Its own reads carry the fix and command.
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { UnauthorizedError } from "../../api/client";
import { getRooms, subscribeRoomEvents, subscribeRoomResync } from "../../api/rooms";
import type { RoomsListing } from "../../api/rooms";
import { partError } from "../../api";
import type { PartError } from "../../api";
import { useStore } from "../../state";
import { usePageVisible } from "../../ui";
import { createListingHolder } from "./listing";

/** An event waits this long for its neighbours. */
const EVENT_DELAY_MS = 300;

export interface ListingView {
  listing: RoomsListing | null;
  error: PartError | null;
  /** False while the rows may be from before this screen mounted (listing.ts). */
  isFresh: boolean;
  refresh(): void;
}

/** `error` keeps the rows; `refresh` reads now, as mounting does. A 401 signs the page out. */
export function useRoomsListing(options: {
  seed: RoomsListing | null;
  seedError: string | null;
  pollMs?: number;
}): ListingView {
  const { seed, seedError, pollMs } = options;
  const [holder] = useState(() => createListingHolder(Date.now, seed));
  const held = useSyncExternalStore(holder.subscribe, holder.get, holder.get);
  const { dispatch } = useStore();
  const isVisible = usePageVisible();

  const refresh = useCallback(() => {
    holder.read(getRooms).catch((error: unknown) => {
      if (!(error instanceof UnauthorizedError)) throw error;
      dispatch({ type: "auth", auth: "out" });
    });
  }, [holder, dispatch]);

  useEffect(() => {
    if (seed) holder.seed(seed);
  }, [holder, seed]);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const offEvents = subscribeRoomEvents((event) => {
      if (event.type === "room.unread") holder.patch(event.data.room, event.data.unread);
      if (event.type !== "room.changed") return;
      if (!event.data.parts.some((part) => part === "list" || part === "head")) return;
      timer ??= setTimeout(() => {
        timer = undefined;
        refresh();
      }, EVENT_DELAY_MS);
    });
    const offResync = subscribeRoomResync(refresh);
    return () => {
      clearTimeout(timer);
      offEvents();
      offResync();
    };
  }, [holder, refresh]);

  // The frame keeps its last list after you leave the page, so its unread counts can be old, and
  // a thread opened on them opens in the wrong place. A screen that polls reads at once anyway.
  useEffect(() => {
    if (!pollMs) refresh();
  }, [pollMs, refresh]);

  const hasSeedError = seedError !== null;
  useEffect(() => {
    if (hasSeedError) refresh();
  }, [hasSeedError, refresh]);

  useEffect(() => {
    if (!pollMs || !isVisible) return;
    refresh();
    const timer = setInterval(refresh, pollMs);
    return () => clearInterval(timer);
  }, [pollMs, isVisible, refresh]);

  return {
    listing: held.listing ?? seed,
    error: held.error ?? (seedError === null ? null : partError(seedError)),
    isFresh: held.isFresh,
    refresh,
  };
}
