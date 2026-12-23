// What an open room passes its tabs, which tabs a failed read leaves, and the gone room.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { RoomHead, RoomsListing, Standing } from "../../../../src/api/rooms";
import { openRoom } from "../../../../src/toolpages/comms/rooms/nav";
import { RoomBody } from "../../../../src/toolpages/comms/rooms/room/body/RoomBody";
import { RoomPane } from "../../../../src/toolpages/comms/rooms/room/RoomPane";
import type { RoomTabProps } from "../../../../src/toolpages/comms/rooms/room/types";

const reads = vi.hoisted(() => ({ head: {}, part: {} }));

vi.mock("../../../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ state: { agents: { fullAuto: false } } }),
}));
vi.mock("../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomHead: () => reads.head,
  useRoomPart: () => reads.part,
  useRoomWatch: () => {},
  useRoomWorking: () => [{ state: "working" }],
}));
// The composer has its own tests, and needs more of the store than this.
vi.mock("../../../../src/toolpages/comms/rooms/composer", () => ({ default: () => null }));
// The Chat tab says what it was given.
vi.mock("../../../../src/toolpages/comms/rooms/chat", () => ({
  default: {
    id: "chat",
    label: "Chat",
    Panel: ({ blockedWhy, ownerBlockedWhy }: RoomTabProps) => (
      <pre>
        blocked={String(blockedWhy)};owner={String(ownerBlockedWhy)}
      </pre>
    ),
  },
}));

const listing = { rooms: [], dms: [] } as unknown as RoomsListing;
const canAct: RoomHead["you"]["canAct"] = {
  invite: false,
  kickMembers: false,
  kickManagers: false,
  promoteDemote: false,
  grants: false,
  powers: false,
  settings: false,
  mode: false,
  end: false,
  transfer: false,
  clear: false,
};

const render = (over: object) => {
  const room = {
    id: "body",
    name: "Website project",
    kind: "room",
    mode: "full_trust",
    you: { key: "you", role: "manager", canAct },
    standing: { state: "normal" },
    requests: [],
    suggestions: [],
    sharesWaiting: 0,
    fullAuto: false,
    recoveryCodeWaiting: false,
    unchecked: [],
    ...over,
  } as unknown as RoomHead;
  return renderToStaticMarkup(
    <RoomBody
      room={room}
      unread={null}
      listing={listing}
      refreshList={() => {}}
      now={0}
      stale={null}
    />,
  );
};

const removed: Standing = { state: "removed", at: null };
const owner = { you: { key: "you", role: "owner", canAct }, recoveryCodeWaiting: true };

describe("RoomBody", () => {
  it.each<[string, object, "chat" | "agent", string]>([
    ["nothing blocks", {}, "chat", "blocked=null;owner=null"],
    [
      "cut off",
      { standing: removed },
      "chat",
      "blocked=You were removed from this room;owner=null",
    ],
    ["a code to save", owner, "chat", "blocked=null;owner=Save your recovery code first"],
    ["a code waiting, not yours", { recoveryCodeWaiting: true }, "chat", "owner=null"],
    ["an asked tab that's gone", { mode: "chat_only" }, "agent", "blocked=null;"],
  ])("%s", (_, over, tab, expected) => {
    reads.part = { data: null, error: null };
    openRoom("body", { tab });
    expect(render(over)).toContain(expected);
  });

  it.each<[string, object, boolean]>([
    ["a copy is left", { data: { rows: [{}], unchecked: [] }, error: null }, true],
    ["no copy", { data: { rows: [], unchecked: [] }, error: null }, false],
    ["the read failed", { data: null, error: { error: "no" } }, true],
  ])("Files tab after moving down: %s", (_, part, isShown) => {
    reads.part = part;
    // The tab's words come after its label.
    expect(render({ mode: "secure" }).includes(">Files<")).toBe(isShown);
  });
});

describe("RoomPane", () => {
  it("offers Check again where its own reads are failing", () => {
    const data = {
      id: "body",
      name: "Website project",
      kind: "room",
      mode: "chat_only",
      you: { role: "manager" },
      standing: { state: "normal" },
      requests: [],
      suggestions: [],
      sharesWaiting: 0,
      fullAuto: false,
      unchecked: [],
      online: 3,
      memberCount: 4,
    };
    reads.head = { data, error: { code: "", error: "slow" } };
    reads.part = { data: null, error: null };
    const html = renderToStaticMarkup(
      <RoomPane room="body" listing={listing} refreshList={() => {}} now={0} />,
    );
    expect(html).toContain("Not updating: slow");
    expect(html).toContain(">Check again</button>");
    // Who was online is as old as the rest.
    expect(html).not.toContain("3 of 4 online");
  });

  it("keeps the tab's own Check again while the head is stale too", () => {
    const error = { code: "", error: "slow", fix: "", command: "" };
    const data = { id: "body", name: "Website project", kind: "room", mode: "full_trust" };
    const rest = {
      you: {},
      standing: { state: "normal" },
      requests: [],
      suggestions: [],
      unchecked: [],
    };
    reads.head = { data: { ...data, ...rest }, error };
    reads.part = { data: { rows: [], unchecked: [], folder: null, lastSynced: null }, error };
    openRoom("body", { tab: "files" });
    const html = renderToStaticMarkup(
      <RoomPane room="body" listing={listing} refreshList={() => {}} now={0} />,
    );
    // Three buttons: the head's, the waiting shares' and the list's.
    expect(html.split(">Check again</button>")).toHaveLength(4);
    expect(html).not.toContain("working");
  });

  it("only says what it lacks while the list is down too: the fix is on the sheet", () => {
    reads.head = { data: null, error: { code: "", error: "slow", fix: "", command: "" } };
    const html = renderToStaticMarkup(
      <RoomPane room="body" listing={listing} refreshList={() => {}} now={0} isListDown />,
    );
    expect(html).toContain("Couldn&#x27;t read the room: slow");
    expect(html).not.toContain("Check again");
  });

  it("says a room that left this PC is gone, even with an old head in hand", () => {
    reads.head = { data: { name: "Website project" }, error: { code: "no_room", error: "no" } };
    const html = renderToStaticMarkup(
      <RoomPane room="body" listing={listing} refreshList={() => {}} now={0} />,
    );
    expect(html).toContain("That room isn&#x27;t on this PC any more.");
    expect(html).toContain("Close");
  });
});
