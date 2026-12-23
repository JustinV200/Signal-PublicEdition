// The buttons on a member's row and why each is off (spec 8). Pure. Greyed, never hidden.
// `Make owner` is left out: ownership transfer is changing shape (contract Amendment 52).
import type { Member, RoomHead } from "../../../../../api/rooms";
import { NOT_BUILT_WORDS } from "../../../../../rooms";

export type ActionId = "message" | "invite" | "grants" | "powers" | "promote" | "demote" | "kick";

export interface MemberAction {
  id: ActionId;
  label: string;
  offReason: string | null;
}

export interface ActionFlags {
  dmsBuilt: boolean;
  /** Another room you're in that they could be invited to. */
  hasOtherRoom: boolean;
  blockedWhy: string | null;
  ownerBlockedWhy: string | null;
}

const OWNER_ONLY = "Owner only";
const MANAGER_ONLY = "Owner or manager only";
const UNKNOWN_ROLE = "Couldn't check your role";

const LABELS: Record<ActionId, string> = {
  message: "Message",
  invite: "Invite to room…",
  grants: "Grants…",
  powers: "Powers…",
  promote: "Promote",
  demote: "Demote",
  kick: "Kick",
};

/** The changes to their role and rights: what you may do, and whether only an owner ever may. */
function changes(member: Member, room: RoomHead): [ActionId, boolean, boolean][] {
  const can = room.you.canAct;
  if (member.role === "member")
    return [
      ["grants", can.grants, false],
      ["promote", can.promoteDemote, true],
      ["kick", can.kickMembers, false],
    ];
  if (member.role === "manager")
    return [
      ["powers", can.powers, true],
      ["demote", can.promoteDemote, true],
      ["kick", can.kickManagers, true],
    ];
  // The owner's row, and a role nobody could check: nothing to change.
  return [];
}

export function memberActions(member: Member, room: RoomHead, flags: ActionFlags): MemberAction[] {
  if (member.you) return [];
  const { blockedWhy, ownerBlockedWhy } = flags;
  const action = (id: ActionId, offReason: string | null): MemberAction => ({
    id,
    label: LABELS[id],
    offReason,
  });
  const invite = flags.hasOtherRoom ? null : "No other room to invite them to";
  const rows = changes(member, room).map(([id, can, isOwnerOnly]) => {
    let why: string | null = null;
    if (!can) why = isOwnerOnly ? OWNER_ONLY : MANAGER_ONLY;
    if (!can && room.you.role === null) why = UNKNOWN_ROLE;
    return action(id, blockedWhy ?? (isOwnerOnly ? ownerBlockedWhy : null) ?? why);
  });
  return [
    action("message", flags.dmsBuilt ? null : NOT_BUILT_WORDS),
    action("invite", blockedWhy ?? invite),
    ...rows,
  ];
}
