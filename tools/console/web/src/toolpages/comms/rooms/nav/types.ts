// What can be open on the Rooms page, and what a pane that isn't a room is given.
import type { RoomsListing } from "../../../../api/rooms";

export type RoomTabId = "chat" | "agent" | "files" | "code" | "members" | "settings";

export type Place =
  | { kind: "room"; room: string }
  | { kind: "create" }
  | { kind: "join" }
  | { kind: "joining"; room: string; name: string }
  | { kind: "recovery"; room: string; name: string }
  | { kind: "optIn"; room: string; name: string }
  | { kind: "newDm" }
  /** Open nothing: what `Close` on a gone room leaves, and `closePlace` with no last room.
   *  Only placeFor knows it. */
  | { kind: "none" };

/** A place with a pane. */
export type OpenPlace = Exclude<Place, { kind: "none" }>;

export interface NavState {
  /** Null: nothing chosen (placeFor.ts). */
  place: Place | null;
  /** The last room shown this session. */
  lastRoom: string | null;
  tabs: Readonly<Record<string, RoomTabId>>;
  /** A control a panel should focus, asked for once by openRoom or openTab. */
  focus: { room: string; target: string } | null;
  /** Keys of the cards put away with "Not now", for this session. */
  hiddenCards: ReadonlySet<string>;
}

/** What every pane but the room is given. */
export interface PlaceProps<K extends OpenPlace["kind"]> {
  place: Extract<OpenPlace, { kind: K }>;
  listing: RoomsListing;
  refreshList(): void;
  now: number;
}
