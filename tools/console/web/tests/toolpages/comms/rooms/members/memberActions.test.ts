// Who gets which button, on whom, and what greys it.
import { describe, expect, it } from "vitest";
import type { Member, Role, RoomHead } from "../../../../../src/api/rooms";
import { memberActions } from "../../../../../src/toolpages/comms/rooms/members/row/memberActions";
import type { ActionFlags } from "../../../../../src/toolpages/comms/rooms/members/row/memberActions";

const can = (role: Role | null) => ({
  grants: role === "owner" || role === "manager",
  powers: role === "owner",
  promoteDemote: role === "owner",
  kickMembers: role === "owner" || role === "manager",
  kickManagers: role === "owner",
});
const room = (role: Role | null) => ({ you: { role, canAct: can(role) } }) as unknown as RoomHead;
const member = (role: Role | null, you = false) => ({ role, you }) as Member;
const flags: ActionFlags = {
  dmsBuilt: true,
  hasOtherRoom: true,
  blockedWhy: null,
  ownerBlockedWhy: null,
};

const off = (viewer: Role | null, target: Role | null, over: Partial<ActionFlags> = {}) =>
  Object.fromEntries(
    memberActions(member(target), room(viewer), { ...flags, ...over }).map((a) => [
      a.id,
      a.offReason,
    ]),
  );

describe("memberActions", () => {
  it.each<[Role | null, Role | null, object]>([
    ["owner", "member", { message: null, invite: null, grants: null, promote: null, kick: null }],
    ["owner", "manager", { message: null, invite: null, powers: null, demote: null, kick: null }],
    [
      "manager",
      "manager",
      {
        message: null,
        invite: null,
        powers: "Owner only",
        demote: "Owner only",
        kick: "Owner only",
      },
    ],
    [
      "member",
      "member",
      {
        message: null,
        invite: null,
        grants: "Owner or manager only",
        promote: "Owner only",
        kick: "Owner or manager only",
      },
    ],
    ["owner", "owner", { message: null, invite: null }],
    ["owner", null, { message: null, invite: null }],
  ])("%s looking at a %s", (viewer, target, expected) => {
    expect(off(viewer, target)).toEqual(expected);
  });

  it("greys everything but Message when nothing can be written", () => {
    const blocked = off("owner", "member", { blockedWhy: "This room has ended" });
    expect(blocked.message).toBeNull();
    expect([blocked.invite, blocked.grants, blocked.kick]).toEqual(
      Array(3).fill("This room has ended"),
    );
  });

  it("greys owner-only actions until the recovery code is saved, and offers yourself none", () => {
    const unsaved = off("owner", "manager", { ownerBlockedWhy: "Save your recovery code first" });
    expect(unsaved.kick).toBe("Save your recovery code first");
    expect(unsaved.invite).toBeNull();
    expect(memberActions(member("member", true), room("owner"), flags)).toEqual([]);
  });
});
