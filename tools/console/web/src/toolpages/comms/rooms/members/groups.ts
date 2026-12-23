// The Members tab's groups: by role, you first, then online, then by name. Pure. A role the
// daemon didn't give gets its own group, never MEMBERS: that would be a claim.
import type { Member, Role } from "../../../../api/rooms";
import { nameOf } from "../../../../rooms";

const TITLES: readonly (readonly [Role | null, string])[] = [
  ["owner", "OWNER"],
  ["manager", "MANAGERS"],
  ["member", "MEMBERS"],
  [null, "ROLE: COULDN'T CHECK"],
];

export interface MemberGroup {
  title: string;
  members: Member[];
}

const rank = (member: Member) => (member.you ? 0 : member.online ? 1 : 2);

/** Only the groups that have rows. */
export function groupMembers(members: readonly Member[]): MemberGroup[] {
  return TITLES.map(([role, title]) => ({
    title,
    members: members
      .filter((member) => member.role === role)
      .sort((a, b) => rank(a) - rank(b) || nameOf(a).localeCompare(nameOf(b))),
  })).filter((group) => group.members.length > 0);
}
