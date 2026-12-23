// Where the phone page is: a tab, and on Rooms the open room. It is kept in each history
// entry's state, so Back goes room, list, previous tab. Pure; NavContext does the history calls.
import { toMobileTab } from "./tabs";
import type { MobileTab } from "./tabs";

export interface Place {
  tab: MobileTab;
  /** The open room's id; null for the list, and on every other tab. */
  room: string | null;
}

/** A room id: 64 hex characters. */
const ROOM_ID = /^[0-9a-f]{64}$/;

/** What a history entry holds for `place`. */
export function stateOf(place: Place): { mobileTab: MobileTab; mobileRoom: string | null } {
  return { mobileTab: place.tab, mobileRoom: place.room };
}

/** The place a history entry names: Home for a bad tab, the list for a bad room. */
export function placeOf(historyState: unknown): Place {
  const record = historyState as Record<string, unknown> | null;
  const tab = toMobileTab(record?.mobileTab);
  const room = record?.mobileRoom;
  const isRoom = tab === "rooms" && typeof room === "string" && ROOM_ID.test(room);
  return { tab, room: isRoom ? room : null };
}
