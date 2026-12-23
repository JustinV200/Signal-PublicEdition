// Who you can message: the members of the rooms on your list, once each, without yourself
// (contract Amendment 53). Pure.
import type { Member, RoomsListing } from "../../../../api/rooms";
import { plainName } from "../../../../rooms";

const OUT = ["removed", "ended", "left"];

/** The rooms on your list you aren't known to be out of. */
export function yourRooms(listing: RoomsListing) {
  return listing.rooms.filter((row) => !OUT.includes(row.standing.state));
}

export interface Reachable {
  member: Member;
  /** The rooms you share. */
  rooms: string[];
}

export function reachable(
  rooms: readonly { name: string; members: readonly Member[] }[],
): Reachable[] {
  const found = new Map<string, Reachable>();
  for (const room of rooms) {
    for (const member of room.members) {
      if (member.you) continue;
      const seen = found.get(member.key);
      if (!seen) found.set(member.key, { member, rooms: [room.name] });
      else {
        seen.rooms.push(room.name);
        // Online in any room is online.
        if (member.online) seen.member = member;
      }
    }
  }
  return [...found.values()];
}

const bare = (text: string) => text.toLowerCase().replace(/[\s-]/g, "");

/** By name or key, ignoring case; a key matches with or without its spaces or dashes. */
export function matches(member: Member, query: string): boolean {
  const asked = query.trim().toLowerCase();
  if (!asked) return true;
  const name = member.name ? plainName(member.name, Infinity).toLowerCase() : "";
  return name.includes(asked) || bare(member.keyFull).includes(bare(asked));
}
