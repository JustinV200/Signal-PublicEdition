// A rooms listing and a room place, as the nav tests need them.
import type { RoomsListing } from "../../../../src/api/rooms";
import type { Place } from "../../../../src/toolpages/comms/rooms/nav";

export const listing = (ids: string[], lastRoom: string | null = null) =>
  ({
    rooms: ids.map((id, index) => ({ id, name: id, lastActivity: `2026-12-0${index + 1}` })),
    dms: [{ id: "dm" }],
    lastRoom,
  }) as unknown as RoomsListing;

export const room = (id: string): Place => ({ kind: "room", room: id });
