// What the room pane says: the head line under full auto, the standing words, and the email
// consent remembered against asked the first time.
import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { parseRoomsAdvanced } from "../../../../src/api/rooms";
import type { DmRow, RoomHead, RoomRow, Standing } from "../../../../src/api/rooms";
import { NOT_BUILT_WORDS } from "../../../../src/rooms";
import { DmRowButton } from "../../../../src/rooms/list/DmRowButton";
import { InviteCard } from "../../../../src/rooms/list/InviteCard";
import { RoomRowButton } from "../../../../src/rooms/list/RoomRowButton";
import Agent from "../../../../src/toolpages/comms/rooms/agent";
import Members from "../../../../src/toolpages/comms/rooms/members";
import { hideCard } from "../../../../src/toolpages/comms/rooms/nav";
import { roomTitle } from "../../../../src/toolpages/comms/rooms/room/body/roomRow";
import { RoomsAdvanced } from "../../../../src/toolpages/comms/rooms/RoomsAdvanced";
import { HeadLine } from "../../../../src/toolpages/comms/rooms/room/HeadLine";
import { NeedsStack } from "../../../../src/toolpages/comms/rooms/room/NeedsStack";
import type { RoomTabProps } from "../../../../src/toolpages/comms/rooms/room/types";
import { StandingBlock } from "../../../../src/toolpages/comms/rooms/room/StandingBlock";
import {
  EmailConsent,
  emailBlock,
  emailDraftFrom,
} from "../../../../src/toolpages/comms/rooms/shared";
import { reopened, withAddress } from "../../../../src/toolpages/comms/rooms/shared/emailDraft";

const agentPart = vi.hoisted(() => ({ data: null as object | null, error: null as object | null }));

vi.mock("../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomWorking: () => [{ state: "working" }],
  useRoomPart: () => agentPart,
}));
vi.mock("../../../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ state: { agents: { fullAuto: false } } }),
}));

const NOW = Date.parse("2026-12-21T15:00:00Z");

const head = (over: Partial<RoomHead>) =>
  ({
    id: "r",
    name: "Website project",
    kind: "room",
    mode: "full_trust",
    you: { role: "manager" },
    online: 3,
    memberCount: 4,
    lastSynced: "2026-12-21T14:02:00Z",
    syncing: false,
    fullAuto: false,
    sharesWaiting: 0,
    standing: { state: "normal" },
    folder: "C:\\rooms\\Website project",
    unchecked: [],
    ...over,
  }) as RoomHead;

describe("HeadLine", () => {
  it("says mode, role, who is online and that room full auto is on", () => {
    const html = renderToStaticMarkup(
      <HeadLine head={head({ fullAuto: true, sharesWaiting: 1 })} dm={null} now={NOW} />,
    );
    for (const words of [
      "Full trust",
      "you: manager",
      "3 of 4 online",
      "synced",
      "1 file to check",
    ])
      expect(html).toContain(words);
    expect(html).toContain("FULL AUTO");
    expect(html).toContain("room full auto is on for this PC");
    const unsure = head({ you: { role: null } as RoomHead["you"] });
    expect(renderToStaticMarkup(<HeadLine head={unsure} dm={null} now={NOW} />)).toContain(
      "? your role: couldn&#x27;t check",
    );
  });
});

describe("what couldn't be checked", () => {
  it("is said in words, never shown as off or nothing waiting", () => {
    // Amendment 15: these three arrive as null when the read failed.
    const failed = { unchecked: ["suggestions"], suggestions: [] };
    const unknown = { fullAuto: null, requests: null, sharesWaiting: null, ...failed };
    const room = head(unknown as unknown as Partial<RoomHead>);
    const props = { room, refreshList: () => {} } as unknown as RoomTabProps;
    const html = renderToStaticMarkup(
      <>
        <HeadLine head={room} dm={null} now={NOW} />
        <NeedsStack {...props} />
      </>,
    );
    expect(html).toContain("? full auto: couldn&#x27;t check");
    expect(html).not.toContain("FULL AUTO");
    expect(html).toContain("Couldn&#x27;t load the requests.");
    expect(html).toContain("Couldn&#x27;t load the suggestions.");
    expect(html).toContain("Couldn&#x27;t load what&#x27;s waiting to be shared.");
  });
});

describe("StandingBlock", () => {
  const copyStays = /Your copy stays on this PC|If you kept your copy/;

  it.each<[string, Standing, string | null, RegExp, boolean, boolean]>([
    ["no link", { state: "no_link", lastSynced: null }, "f", /Read-only: no link/, false, false],
    ["removed", { state: "removed", at: null }, "f", /Removed</, true, true],
    ["unknown", { state: "unknown" }, "f", /Check again/, false, false],
    ["left", { state: "left" }, "f", /You left this room/, true, false],
    ["left, copy deleted", { state: "left" }, null, /You left this room/, false, false],
  ])("%s", (_, standing, folder, lead, promisesCopy, canLeave) => {
    const html = renderToStaticMarkup(
      <StandingBlock head={head({ standing, folder })} now={NOW} />,
    );
    expect(html).toMatch(lead);
    expect(copyStays.test(html)).toBe(promisesCopy);
    expect(html.includes("Leave room")).toBe(canLeave);
  });
});

describe("EmailConsent", () => {
  const render = (draft: ReturnType<typeof emailDraftFrom>) =>
    renderToStaticMarkup(<EmailConsent draft={draft} onChange={() => {}} />);

  it("shows a remembered address agreed, with Change and no box", () => {
    const draft = emailDraftFrom({ email: { address: "a@b.co", consentedAt: "" } } as never);
    expect(render(draft)).toContain("agreed to keep it for later");
    expect(render(draft)).not.toContain("checkbox");
    expect(emailBlock(draft)).toBeNull();
  });

  it("asks the first time, with the box unticked", () => {
    const draft = emailDraftFrom(null);
    expect(render(draft)).toContain('type="checkbox"');
    expect(render(draft)).not.toContain("checked=");
    expect(emailBlock(draft)).toBe("type an email address first");
    expect(emailBlock({ ...draft, address: "a@b.co" })).toBe("tick the email line first");
  });

  it("is consented to afresh after Change", () => {
    const remembered = { address: "a@b.co", isAgreed: true, isOpen: false };
    expect(reopened(remembered)).toMatchObject({ isAgreed: false, isOpen: true });
  });

  it("unticks when the address is edited", () => {
    const agreed = { address: "a@b.co", isAgreed: true, isOpen: true };
    expect(withAddress(agreed, "a@b.com")).toMatchObject({ address: "a@b.com", isAgreed: false });
  });
});

describe("a room's live facts", () => {
  const facts = ["3 of 4 online", "synced", "you: manager"];

  it.each<[Standing, boolean, boolean]>([
    [{ state: "normal" }, true, true],
    [{ state: "below_mode", yourMode: "secure" }, true, true],
    [{ state: "no_link", lastSynced: null }, false, true],
    [{ state: "removed", at: null }, false, false],
    [{ state: "ended", at: null }, false, false],
    [{ state: "left" }, false, false],
    [{ state: "unknown" }, false, false],
  ])("in the head and row, standing %o", (standing, hasPresence, hasRole) => {
    const line = renderToStaticMarkup(<HeadLine head={head({ standing })} dm={null} now={NOW} />);
    expect(facts.map((words) => line.includes(words))).toEqual([hasPresence, hasPresence, hasRole]);
    const row = {
      id: "r",
      name: "C",
      standing,
      online: 3,
      members: 4,
      unchecked: [],
    } as unknown as RoomRow;
    const button = renderToStaticMarkup(
      <RoomRowButton row={row} isOpen={false} now={NOW} note={null} onOpen={() => {}} />,
    );
    // The words and the button's label both.
    expect(button.split("3 of 4 online").length - 1).toBe(hasPresence ? 2 : 0);
    // Unknown is said on the row itself too, not only in its label.
    if (standing.state === "unknown")
      expect(button).toContain(">? couldn&#x27;t check membership<");
    // While the list isn't updating, who was online is old.
    const stale = renderToStaticMarkup(
      <RoomRowButton row={row} isOpen={false} isStale now={NOW} note={null} onOpen={() => {}} />,
    );
    expect(stale).not.toContain("online");
  });
});

describe("cut off, nothing shows as live", () => {
  const standing: Standing = { state: "no_link", lastSynced: null };

  it("not a sync in progress, nor a direct message's online state", () => {
    const syncing = (over: object) =>
      renderToStaticMarkup(
        <HeadLine head={head({ syncing: true, ...over })} dm={null} now={NOW} />,
      );
    expect(syncing({})).toContain("syncing");
    expect(syncing({ standing })).not.toContain("syncing");
    const dm = { state: "open", online: false, lastSeen: null } as unknown as DmRow;
    const facts = (over: object) =>
      renderToStaticMarkup(<HeadLine head={head({ kind: "dm", ...over })} dm={dm} now={NOW} />);
    expect(facts({})).toContain("offline");
    expect(facts({ standing })).not.toContain("offline");
  });

  it("nor who is online or a sync in progress while the pane isn't updating", () => {
    const dm = { state: "open", online: false, lastSeen: null } as unknown as DmRow;
    const line = renderToStaticMarkup(
      <HeadLine head={head({ kind: "dm" })} dm={dm} now={NOW} isStale />,
    );
    expect(line).not.toContain("offline");
    const busy = head({ syncing: true });
    const syncing = renderToStaticMarkup(<HeadLine head={busy} dm={null} now={NOW} isStale />);
    expect(syncing).not.toContain("syncing");
  });

  it("nor a working agent", () => {
    const Words = Agent.Words!;
    const words = (room: RoomHead, isStale = false, unread = 0) => {
      const props = { room, unread: { agent: unread }, isStale } as unknown as RoomTabProps;
      return renderToStaticMarkup(<Words {...props} />);
    };
    expect(words(head({}))).toContain("working");
    expect(words(head({ standing }))).toBe("");
    expect(words(head({}), true)).toBe("");
    // The agent part failing alone, with old asks kept or never read.
    for (const data of [{ asks: [] }, null]) {
      Object.assign(agentPart, { data, error: { error: "down" } });
      expect(words(head({}))).toBe("? couldn&#x27;t check");
      expect(words(head({}), false, 3)).toBe("3 new");
    }
    expect(words(head({ standing: { state: "ended", at: null } }))).toBe("");
    // A daemon without the route hasn't failed.
    agentPart.error = { error: NOT_BUILT_WORDS };
    expect(words(head({}), false, 3)).toBe("3 new");
    expect(words(head({}))).toBe("");
    Object.assign(agentPart, { data: null, error: null });
  });
});

describe("a direct message's row", () => {
  it("drops who is online while the list isn't updating", () => {
    const dm = {
      id: "d",
      person: { name: "Ali", keyShort: "AB" },
      online: false,
      lastSeen: "2026-12-21T14:02:00Z",
      unread: null,
      folder: false,
    } as unknown as DmRow;
    const row = (isStale: boolean) =>
      renderToStaticMarkup(
        <DmRowButton dm={dm} isOpen={false} now={NOW} isStale={isStale} onOpen={() => {}} />,
      );
    expect(row(false)).toContain("offline");
    expect(row(true)).not.toMatch(/offline|last seen/);
  });
});

describe("two people with one name", () => {
  const sam = (keyShort: string) => ({ name: "Sam", keyShort, keyFull: keyShort, label: "new" });
  const twins = [sam("5B0D E4A8"), sam("C4C4 E4A8")];

  it.each<[string, (person: object) => ReactElement]>([
    [
      "an invite",
      (person) => (
        <InviteCard
          invite={{ inviter: person, roomName: "Club", expiresAt: "" } as never}
          now={NOW}
          actions={null}
        />
      ),
    ],
    [
      "a DM row",
      (person) => (
        <DmRowButton dm={{ person } as never} isOpen={false} now={NOW} onOpen={() => {}} />
      ),
    ],
    [
      "a DM's title",
      (person) => <>{roomTitle({ rooms: [], dms: [{ id: "d", person }] } as never, "d", null)}</>,
    ],
  ])("give different lines on %s, each with the key before the name", (_, line) => {
    twins.forEach((person) => {
      // Markup and isolates aside, nothing stands between the two.
      const words = renderToStaticMarkup(line(person)).replace(/<[^>]*>|[\u2068\u2069]/g, "");
      expect(words).toContain(`${person.keyShort} Sam`);
    });
  });
});

describe("a direct message the list lacks", () => {
  it("isn't titled with the name the other person chose", () => {
    const listing = { rooms: [], dms: [] } as never;
    expect(roomTitle(listing, "d", { name: "Sam", kind: "dm" })).toBe("Direct message");
  });
});

describe("needs you", () => {
  const requests = [true, true, false, false].map((youCanVote, index) => ({
    id: `q${index}`,
    at: null,
    youCanVote,
    via: "code",
    joiner: { keyShort: "9F9F 0C1D", name: null },
    approved: [],
    waitingOn: [],
  }));
  const room = head({
    requests,
    suggestions: [],
    sharesWaiting: 0,
  } as unknown as Partial<RoomHead>);
  const props = { room, refreshList: () => {} } as unknown as RoomTabProps;

  it("shows two cards and says how many more, and counts only votes still yours", () => {
    expect(renderToStaticMarkup(<NeedsStack {...props} />)).toContain("+ 2 more in Members");
    const Words = Members.Words!;
    expect(renderToStaticMarkup(<Words {...props} />)).toBe("2 to vote");
    const unread = { ...props, room: { ...room, requests: null } };
    expect(renderToStaticMarkup(<Words {...unread} />)).toBe("? couldn&#x27;t check");
  });

  it("offers to opt in from the standing once the card is put away", () => {
    const standing: Standing = { state: "below_mode", yourMode: "secure" };
    const block = () => renderToStaticMarkup(<StandingBlock head={head({ standing })} now={NOW} />);
    expect(block()).not.toContain("Review and opt in");
    hideCard("optIn:r");
    expect(block()).toContain("Review and opt in");
  });
});

describe("Advanced", () => {
  it("shows a relay's address whole", () => {
    const link = { name: "Sam", path: "relay", relay: "[2001:db8::1]:443", rttMs: 74 };
    const extra = { keyFull: "AB12", nodeId: "n", roomsFolder: "f", links: [link], unchecked: [] };
    const html = renderToStaticMarkup(
      <RoomsAdvanced data={{ extra, settings: [], status: null }} />,
    );
    expect(html).toContain("relay ([2001:db8::1]:443)");
  });

  it("says what couldn't be checked, never none or unknown", () => {
    const extra = {
      keyFull: "AB12-CD34",
      nodeId: "n",
      roomsFolder: null,
      links: [],
      unchecked: ["links", "roomsFolder"],
    };
    expect(parseRoomsAdvanced(extra).unchecked).toHaveLength(2);
    const html = renderToStaticMarkup(
      <RoomsAdvanced data={{ extra, settings: [], status: null }} />,
    );
    expect(html).toContain("Couldn&#x27;t check the links.");
    expect(html).toContain("Couldn&#x27;t check the rooms folder.");
    expect(html).not.toContain("no live links");
    expect(html).not.toContain("not known yet");
  });
});
