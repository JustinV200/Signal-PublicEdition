// A room's or DM's entry in the list, which may lag behind the room itself or lack it.
import type { RoomHead, RoomsListing, Unread } from "../../../../../api/rooms";
import { keyedName, plainName } from "../../../../../rooms";

const UNLISTED_DM_TITLE = "Direct message";

export function rowFor(listing: RoomsListing, room: string) {
  return {
    row: listing.rooms.find((entry) => entry.id === room) ?? null,
    dm: listing.dms.find((entry) => entry.id === room) ?? null,
  };
}

/**
 * What to call the room, as safe text: a DM's person with their key, else the head's name, else
 * the list's; "" when neither has it. A DM the list lacks is `Direct message`: its head's name
 * is whatever the other person chose, with no key to tell them apart.
 */
export function roomTitle(
  listing: RoomsListing,
  room: string,
  head: (Pick<RoomHead, "name" | "kind"> & Partial<Pick<RoomHead, "dm">>) | null | undefined,
): string {
  const { row, dm } = rowFor(listing, room);
  // The head's own row first: the list may lag, and lacks an earlier conversation.
  const person = head?.dm?.person ?? dm?.person;
  if (person) return keyedName(person);
  if (head?.kind === "dm" && !row) return UNLISTED_DM_TITLE;
  const name = head?.name ?? row?.name ?? null;
  // Cut by width in the sheet head; this only bounds a pathological name.
  return name === null ? "" : plainName(name, 200);
}

export function unreadFor(listing: RoomsListing, room: string): Unread | null {
  const { row, dm } = rowFor(listing, room);
  return (row ?? dm)?.unread ?? null;
}
