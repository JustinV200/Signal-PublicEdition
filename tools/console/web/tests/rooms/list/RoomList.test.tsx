// The room list: group order, a row's words, untrusted names, an unknown unread and the note.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { RoomRow, RoomsListing } from "../../../src/api/rooms";
import { RoomList } from "../../../src/rooms/list/RoomList";
import { PersonLabel } from "../../../src/rooms/people/PersonLabel";

/** This PC's own full auto, which a room's badge must never follow. */
const local = vi.hoisted(() => ({ fullAuto: false }));
vi.mock("../../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ state: { agents: local } }),
}));

const NOW = Date.parse("2026-12-21T15:00:00Z");

const row = (over: Partial<RoomRow>): RoomRow => ({
  id: "a",
  name: "Website project",
  mode: "full_trust",
  role: "member",
  online: 3,
  members: 4,
  unread: { chat: 3, agent: 0, mentions: 0, events: 0 },
  toVote: 0,
  sharesWaiting: 0,
  fullAuto: false,
  standing: { state: "normal" },
  lastActivity: null,
  unchecked: [],
  ...over,
});

const listing = (over: Partial<RoomsListing>): RoomsListing => ({
  rooms: [],
  dms: [],
  dmRequests: [],
  dmsBuilt: true,
  invites: [],
  joining: [],
  lastRoom: null,
  toVote: 0,
  unread: 0,
  unchecked: [],
  ...over,
});

const render = (value: RoomsListing, rowNote?: (room: string) => string | null) =>
  renderToStaticMarkup(
    <RoomList
      listing={value}
      openId="a"
      now={NOW}
      onOpen={() => {}}
      onOpenJoining={() => {}}
      inviteActions={() => null}
      rowNote={rowNote}
    />,
  );

describe("RoomList", () => {
  it("shows the groups in order and leaves empty ones out", () => {
    const html = render(
      listing({
        rooms: [row({ toVote: 1 })],
        joining: [{ room: "j", name: "Lab", stage: "requested", votesLeft: 2, unchecked: [] }],
      }),
    );
    expect([...html.matchAll(/<h3[^>]*>([^<]+)</g)].map((found) => found[1])).toEqual([
      "Join requests",
      "Joining",
      "Rooms",
    ]);
  });

  it("says which lists may be short, even with nothing in them", () => {
    const html = render(listing({ unchecked: ["rooms", "invites", "joining"] }));
    expect(html).toContain("load every room.");
    expect(html).toContain("load your invites.");
    expect(html).not.toContain("joining.");
    expect(render(listing({}))).not.toContain("load");
  });

  it("words a row and reads it out, newest activity first", () => {
    const html = render(
      listing({
        rooms: [
          row({ id: "b", name: "Older", lastActivity: "2026-12-20T10:00:00Z" }),
          row({ toVote: 1, lastActivity: "2026-12-21T10:00:00Z" }),
        ],
      }),
    );
    expect(html).toContain(
      'aria-label="Website project, 3 new, Full trust, 3 of 4 online, 1 to vote" data-room="a"',
    );
    expect(html.indexOf('data-room="a"')).toBeLessThan(html.indexOf('data-room="b"'));
    expect(html.match(/aria-current/g)).toHaveLength(1);
  });

  it("keeps a hostile name as text and shows no count for an unread it can't read", () => {
    const html = render(listing({ rooms: [row({ name: "<img src=x>\u202E", unread: null })] }));
    // Markup characters are not name characters.
    expect(html).toContain("img srcx");
    expect(html).not.toContain("<img");
    expect(html).not.toContain("\u202E");
    expect(html).not.toMatch(/\bnew\b/);
  });

  it.each(["toVote", "sharesWaiting", "fullAuto"])(
    "says it couldn't check when %s is null",
    (field) => {
      local.fullAuto = true;
      const html = render(listing({ rooms: [row({ [field]: null })] }));
      local.fullAuto = false;
      expect(html).toContain('online, ? couldn&#x27;t check everything"');
      expect(html).toContain(">? couldn&#x27;t check everything</span>");
      expect(html).not.toMatch(/0 to vote|0 file|FULL AUTO/);
    },
  );

  it("cleans a known label, which quotes another room's name", () => {
    const person = { name: "Sam", keyShort: "K", label: "known" as const };
    const html = renderToStaticMarkup(
      <PersonLabel person={{ ...person, labelText: "known: you share \u202EspO" }} />,
    );
    expect(html).toContain("known: you share spO");
    expect(html).not.toContain("\u202E");
  });

  it("shows a row's note in the row and at the end of its label", () => {
    const html = render(listing({ rooms: [row({})] }), () => "save its recovery code");
    expect(html).toContain('online, save its recovery code"');
    expect(html).toMatch(/<\/svg> save its recovery code</);
  });
});
