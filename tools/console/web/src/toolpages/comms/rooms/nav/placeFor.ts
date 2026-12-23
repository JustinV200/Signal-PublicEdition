// Which pane shows: the one the owner opened, else (side by side only) a room worth opening.
import type { RoomsListing } from "../../../../api/rooms";
import { sortRooms } from "../../../../rooms";
import type { OpenPlace, Place } from "./types";

/** Null: the list alone, or the empty pane. */
export function placeFor(
  place: Place | null,
  lastRoom: string | null,
  listing: RoomsListing,
  isStacked: boolean,
): OpenPlace | null {
  // Kept even when the list lacks the room: the list may be seconds old.
  if (place) return place.kind === "none" ? null : place;
  if (isStacked) return null;
  // The last room shown, listed or not: if it is gone, its pane says so.
  if (lastRoom) return { kind: "room", room: lastRoom };
  const listed = new Set([...listing.rooms, ...listing.dms].map((row) => row.id));
  const room = [
    listing.lastRoom,
    ...sortRooms(listing.rooms).map((row) => row.id),
    ...listing.dms.map((row) => row.id),
  ].find((id): id is string => Boolean(id) && listed.has(id as string));
  return room ? { kind: "room", room } : null;
}
