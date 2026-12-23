// The member list: groups, a row's words and unknowns, which key Kick acts on, what else a
// change did. The tick forms are in tickForm.test.tsx.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { Member, RoomHead, RoomsListing } from "../../../../../src/api/rooms";
import { alsoLines, kickMember } from "../../../../../src/api/rooms";
import { AlsoNotes } from "../../../../../src/toolpages/comms/rooms/members/AlsoNotes";
import { groupMembers } from "../../../../../src/toolpages/comms/rooms/members/groups";
import { MemberRow } from "../../../../../src/toolpages/comms/rooms/members/row/MemberRow";
import { useMemberWrites } from "../../../../../src/toolpages/comms/rooms/members/row/useMemberWrites";

vi.mock("../../../../../src/api/rooms", async (original) => ({
  ...(await original<object>()),
  kickMember: vi.fn(async () => ({ kind: "done", also: ["Sam lost invite."] })),
}));
vi.mock("../../../../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ dispatch: () => {} }),
}));
vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  refreshRoom: () => {},
}));

const member = (key: string, over: Partial<Member> = {}): Member => ({
  key,
  keyShort: `K-${key}`,
  keyFull: key,
  name: key,
  role: "member",
  label: null,
  labelText: "",
  you: false,
  online: true,
  lastSeen: null,
  grants: [],
  powers: [],
  mode: "full_trust",
  optedIn: true,
  optInText: null,
  ...over,
});

const listing = { rooms: [], unchecked: [], dmsBuilt: true } as unknown as RoomsListing;
const render = (over: Partial<Member>, warnings?: string[]) => {
  const room = {
    id: "room",
    you: { role: "member", canAct: {} },
  } as unknown as RoomHead;
  return renderToStaticMarkup(
    <MemberRow
      room={room}
      member={member("sam", over)}
      editor={null}
      onEditor={() => {}}
      onAlso={() => {}}
      warnings={warnings}
      listing={listing}
      refreshList={() => {}}
      blockedWhy={null}
      ownerBlockedWhy={null}
      unread={null}
      now={0}
    />,
  );
};

describe("member list", () => {
  it("groups by role, you first then online then name, an unknown role apart", () => {
    const groups = groupMembers([
      member("zed"),
      member("amy", { online: false }),
      member("me", { you: true }),
      member("boss", { role: "owner" }),
      member("odd", { role: null }),
    ]);
    expect(groups.map((g) => [g.title, g.members.map((m) => m.key)])).toEqual([
      ["OWNER", ["boss"]],
      ["MEMBERS", ["me", "zed", "amy"]],
      ["ROLE: COULDN'T CHECK", ["odd"]],
    ]);
  });

  it("says a row's rights and unknowns, a shared reason once, and a warning", () => {
    const html = render(
      {
        role: "manager",
        online: null,
        grants: ["invite"],
        powers: ["clear"],
        mode: "secure",
        optInText: "sam: still Secure",
      },
      ["forked posts"],
    );
    expect(html).toContain("? couldn&#x27;t check");
    expect(html).toContain("can invite");
    expect(html).toContain("powers: Clear");
    expect(html).toContain("still Secure (hasn&#x27;t opted in)");
    expect(html).toContain("! forked posts");
    // Powers, Demote and Kick share it: once as text (and on each button's own attributes).
    expect(html.split("> Owner only<")).toHaveLength(2);
    expect(render({ role: null })).toContain("couldn&#x27;t check role");
    const unread = render({ mode: null, optInText: "sam: still ?" });
    expect(unread).toContain("couldn&#x27;t check mode");
    expect(unread).not.toContain("Chat only");
  });

  it("kicks the row's own key and passes on what else changed", async () => {
    let kick: (() => Promise<void>) | undefined;
    const report = vi.fn();
    function Probe({ id }: { id: string }) {
      const writes = useMemberWrites("room", id, () => {}, report);
      kick = () => writes.change("kick");
      return null;
    }
    renderToStaticMarkup(<Probe id="jo" />);
    await kick?.();
    expect(kickMember).toHaveBeenCalledExactlyOnceWith("room", "jo");
    expect(report).toHaveBeenCalledExactlyOnceWith("Kick", ["Sam lost invite."]);
  });

  it.each<[unknown, string]>([
    [["Sam lost invite."], "This also changed:</p><ul"],
    [undefined, "may have changed something else"],
    [["Sam lost invite.", 7], "may have changed something else"],
  ])("shows a change's `also`, never reading an odd one as none: %j", (sent, shown) => {
    const note = { id: 1, room: "room", what: "Kick K-sam", also: alsoLines(sent) };
    expect(renderToStaticMarkup(<AlsoNotes notes={[note]} dismiss={() => {}} />)).toContain(shown);
  });
});
