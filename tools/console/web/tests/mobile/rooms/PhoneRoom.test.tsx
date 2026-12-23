// An open room and the list on the phone: what needs the PC says so and offers no button, a
// room you can't write in keeps what you typed, and a room you've left shows it still.
import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { RoomHead, RoomsListing } from "../../../src/api/rooms";
import { PhoneRoom } from "../../../src/mobile/rooms/PhoneRoom";
import { PhoneRoomList } from "../../../src/mobile/rooms/PhoneRoomList";
import { editDraft } from "../../../src/mobile/rooms/sendRoom";
import type { ListingView } from "../../../src/rooms";

const held = vi.hoisted(() => ({ head: null as unknown }));
vi.mock("../../../src/state", () => ({ useStore: () => ({ dispatch: () => {} }) }));
vi.mock("../../../src/rooms/live/useRoomReads", () => ({
  refreshRoom: () => {},
  useRoomHead: () => ({ data: held.head, error: null }),
  useRoomPart: () => ({ data: null, error: null }),
  useRoomWorking: () => [],
}));
vi.mock("../../../src/rooms/live/send/useRoomWatch", () => ({ useRoomWatch: () => {} }));
vi.mock("../../../src/rooms/chat/ChatThread", () => ({ ChatThread: () => "the chat" }));

const head = (over: object = {}) =>
  ({
    id: "r",
    name: "Design",
    kind: "room",
    mode: "full_trust",
    online: 2,
    memberCount: 3,
    standing: { state: "normal" },
    ...over,
  }) as unknown as RoomHead;

const listing = (over: object = {}) =>
  ({
    rooms: [],
    dms: [],
    invites: [],
    joining: [],
    unchecked: [],
    ...over,
  }) as unknown as RoomsListing;

const view = (rows: object[]): ListingView => ({
  listing: listing({ rooms: rows }),
  error: null,
  isFresh: true,
  refresh: () => {},
});

/** The words on screen and the buttons' labels. */
function draw(element: ReactElement) {
  const html = renderToStaticMarkup(element);
  return {
    html,
    words: html.replace(/<[^>]*>/g, "").replaceAll("&#x27;", "'"),
    buttons: [...html.matchAll(/<button[^>]*>(.*?)<\/button>/g)].map((found) => found[1]),
  };
}

const row = (toVote: number | null) => ({ id: "r", toVote, unread: null });

describe("PhoneRoom", () => {
  it.each<[string, number | null, string]>([
    ["votes waiting", 2, "2 to vote. Vote at your PC: votes sign the room log."],
    ["votes unchecked", null, "Couldn't check for join requests."],
    ["nothing waiting", 0, "Files, members, code and settings are on your PC."],
  ])("says what is at the PC with %s", (_name, toVote, line) => {
    held.head = head();
    const drawn = draw(<PhoneRoom roomId="r" view={view([row(toVote)])} />);
    expect(drawn.words).toContain(line);
    expect(drawn.buttons).toEqual(["‹ Rooms", "Chat", "Agent", "Send"]);
  });

  it("offers no agent in a Chat only room, and keeps the text where nothing can be sent", () => {
    held.head = head({ mode: "chat_only", standing: { state: "ended", at: null } });
    editDraft("r", "half a thought");
    const drawn = draw(<PhoneRoom roomId="r" view={view([row(0)])} />);
    expect(drawn.buttons).not.toContain("Agent");
    expect(drawn.words).toContain("This room has ended");
    expect(drawn.html).toContain("half a thought");
    expect(drawn.html).toMatch(/<button[^>]*disabled[^>]*>Send/);
  });

  it("shows what was typed in a room that left the list", () => {
    held.head = head();
    editDraft("r", "half a thought");
    const drawn = draw(<PhoneRoom roomId="r" view={view([])} />);
    expect(drawn.words).toContain("You're not in this room any more.");
    expect(drawn.html).toContain("half a thought");
    expect(drawn.buttons).toEqual(["‹ Rooms"]);
  });
});

describe("PhoneRoomList", () => {
  const list = (value: RoomsListing) =>
    draw(<PhoneRoomList listing={value} isStale={false} now={0} onOpen={() => {}} />);

  it("answers no invite and offers no New DM", () => {
    const invite = {
      invite: "i",
      room: "r2",
      roomName: "Ops",
      mode: "secure",
      inviter: { key: "a", name: "Ali", keyShort: "A 1", keyFull: "" },
      expiresAt: "2026-12-30T00:00:00Z",
    };
    const drawn = list(listing({ invites: [invite] }));
    expect(drawn.words).toContain("Do this at your PC.");
    expect(drawn.buttons).toEqual([]);
  });

  it("claims no rooms only when the lists were read in full", () => {
    expect(list(listing()).words).toContain("No rooms yet.");
    expect(list(listing({ unchecked: ["rooms"] })).words).toContain("Couldn't load every room.");
  });
});
