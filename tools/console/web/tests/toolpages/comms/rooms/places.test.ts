// The Rooms page's pure rules: which pane shows, which tabs a room has, which cards need you,
// and when opening counts as having moved.
import { describe, expect, it, vi } from "vitest";
import type { RoomHead, RoomsListing } from "../../../../src/api/rooms";
import {
  closePlace,
  currentPlace,
  isStillHere,
  noteShown,
  openPlace,
  openRoom,
  openTab,
  placeFor,
  placeMark,
  sendLastOpen,
  takeFocus,
} from "../../../../src/toolpages/comms/rooms/nav";
import { listing, room } from "./listing";
import type { Place } from "../../../../src/toolpages/comms/rooms/nav";
import { focusMove, isOutside, pickRow } from "../../../../src/toolpages/comms/rooms/paneFocus";
import { stackCards } from "../../../../src/toolpages/comms/rooms/room/stackCards";
import { shownTabs } from "../../../../src/toolpages/comms/rooms/room/tabs";

describe("placeFor", () => {
  it.each<[string, Place | null, string | null, RoomsListing, boolean, Place | null]>([
    ["the opened place, listed or not", room("new"), "a", listing(["a"]), false, room("new")],
    ["nothing by itself when stacked", null, "a", listing(["a"]), true, null],
    ["this session's last room", null, "a", listing(["a", "b"], "b"), false, room("a")],
    ["the last room shown, though the list lacks it", null, "x", listing(["a"]), false, room("x")],
    ["the console's last room", null, null, listing(["a", "b"], "a"), false, room("a")],
    ["not the console's when it isn't listed", null, null, listing(["a"], "x"), false, room("a")],
    ["nothing after `Close`", { kind: "none" }, null, listing(["a"]), false, null],
    ["the newest room", null, null, listing(["a", "b"]), false, room("b")],
    ["a DM when there is no room", null, null, listing([]), false, room("dm")],
    [
      "nothing to open",
      null,
      null,
      { rooms: [], dms: [], lastRoom: null } as unknown as RoomsListing,
      false,
      null,
    ],
  ])("%s", (_, place, last, list, isStacked, expected) => {
    expect(placeFor(place, last, list, isStacked)).toEqual(expected);
  });
});

describe("shownTabs", () => {
  it.each<[RoomHead["kind"], RoomHead["mode"], boolean, boolean, string]>([
    ["room", "full_trust", false, false, "chat agent files code members settings"],
    ["room", "secure", false, false, "chat agent code members settings"],
    ["room", "read_only_agent", false, true, "chat agent files members settings"],
    ["room", "chat_only", false, false, "chat members settings"],
    ["dm", "chat_only", false, false, "chat settings"],
    ["dm", "chat_only", true, false, "chat files settings"],
  ])("%s %s folder %s files %s", (kind, mode, folder, hasFiles, tabs) => {
    expect(shownTabs({ kind, mode }, { folder }, hasFiles).join(" ")).toBe(tabs);
  });
});

describe("stackCards", () => {
  const head = (over: object) =>
    ({
      id: "r",
      recoveryCodeWaiting: false,
      optInNeeded: false,
      requests: [
        { id: "undated", at: null },
        { id: "old", at: "2026-12-01T10:00:00Z" },
        { id: "new", at: "2026-12-02T10:00:00Z" },
      ],
      suggestions: [{ id: "s", at: "2026-12-03T10:00:00Z" }],
      ...over,
    }) as unknown as RoomHead;

  it.each<[string, object, boolean, string[], string[], number]>([
    ["requests newest first, undated last", {}, false, [], ["request:new", "request:old"], 2],
    [
      "a waiting code leads",
      { recoveryCodeWaiting: true },
      false,
      [],
      ["newOwner:r", "request:new"],
      3,
    ],
    ["a held code too", {}, true, [], ["newOwner:r", "request:new"], 3],
    ["opt in next", { optInNeeded: true }, false, [], ["optIn:r", "request:new"], 3],
    [
      "not when put away",
      { optInNeeded: true },
      false,
      ["optIn:r"],
      ["request:new", "request:old"],
      2,
    ],
    [
      "one you can still vote on before newer ones you voted on",
      {
        requests: [
          { id: "voted", at: "2026-12-03T10:00:00Z", youCanVote: false },
          { id: "open", at: "2026-12-01T10:00:00Z", youCanVote: true },
        ],
      },
      false,
      [],
      ["request:open", "request:voted"],
      1,
    ],
  ])("%s", (_, over, hasHeld, hidden, keys, more) => {
    const cards = stackCards(head(over), hasHeld, new Set(hidden));
    expect(cards.shown.map((card) => card.key)).toEqual(keys);
    expect(cards.more).toBe(more);
  });
});

describe("the place mark", () => {
  it("counts moves, not repeats or a tab change in the room on screen", () => {
    const start = placeMark();
    noteShown("a");
    openTab("a", "members");
    expect(placeMark()).toBe(start);
    openPlace({ kind: "create" });
    openPlace({ kind: "create" });
    expect(placeMark()).toBe(start + 1);
    closePlace();
    closePlace();
    expect(placeMark()).toBe(start + 2);
  });
});

describe("the room on screen", () => {
  it("stays open when the list drops it, though nobody chose it", () => {
    closePlace();
    noteShown("shown");
    expect(placeFor(currentPlace(), "shown", listing(["a"]), false)).toEqual(room("shown"));
    noteShown(null);
  });
});

describe("an asked-for focus", () => {
  it("is taken once, and dropped when the open place changes", () => {
    openRoom("f", { focus: "leave" });
    expect([takeFocus("f", "leave"), takeFocus("f", "leave")]).toEqual([true, false]);
    for (const go of [() => openPlace({ kind: "join" }), closePlace]) {
      openRoom("f", { focus: "leave" });
      go();
      expect(takeFocus("f", "leave")).toBe(false);
    }
    // Opening the room again without asking drops it too.
    openRoom("f", { focus: "leave" });
    openRoom("f");
    expect(takeFocus("f", "leave")).toBe(false);
  });
});

describe("isStillHere", () => {
  it.each([
    [true, 2, 2, true],
    [true, 2, 3, false],
    [false, 2, 2, false],
  ])("mounted %s, noted %s, now %s", (isMounted, noted, current, expected) => {
    expect(isStillHere(isMounted, noted, current)).toBe(expected);
  });
});

describe("the last-opened room", () => {
  it("is compared with what this window sent, the list only before that", () => {
    const sent: string[] = [];
    const send = (id: string) => Promise.resolve(sent.push(id));
    sendLastOpen("a", "a", send);
    // The list keeps saying `a`: it is as old as the list.
    for (const id of ["b", "b", "a"]) sendLastOpen(id, "a", send);
    expect(sent).toEqual(["b", "a"]);
  });

  it("is sent again after a failed write", async () => {
    const send = vi.fn(() => Promise.reject(new Error("no")));
    sendLastOpen("c", null, send);
    await Promise.resolve();
    await Promise.resolve();
    sendLastOpen("c", null, send);
    expect(send).toHaveBeenCalledTimes(2);
  });
});

describe("focus after the pane changes", () => {
  it.each<[string, string | null, boolean, boolean, string]>([
    ["back to the list when stacked", null, false, true, "list"],
    ["nowhere with the empty pane", null, false, false, "stay"],
    ["a room picked from the list, side by side", "room:a", true, false, "stay"],
    ["a room when stacked", "room:a", true, true, "pane"],
    ["any other pane", "create", false, false, "pane"],
  ])("%s", (_, key, isRoom, isStacked, expected) => {
    expect(focusMove({ key, isRoom, isStacked })).toBe(expected);
  });

  it.each([
    [["joining", "last"], "joining"],
    [["missing", "last"], "last"],
    [[null, "missing"], null],
  ])("picks the row of %o", (wanted, expected) => {
    expect(pickRow(["last", "joining"], wanted)).toBe(expected);
  });

  it("stays put when the owner is somewhere else", () => {
    const pane = { key: "recovery:a", isRoom: false, isStacked: false };
    expect(focusMove({ ...pane, isElsewhere: true })).toBe("stay");
  });

  it.each<[string, string | null, boolean]>([
    ["nothing", null, false],
    ["body", "body", false],
    ["inside the view", "inside", false],
    ["the chat box", "chat", true],
  ])("counts focus on %s as elsewhere: %s", (_, active, expected) => {
    const root = { contains: (node: string) => node === "inside" };
    expect(isOutside(active, "body", root)).toBe(expected);
  });
});
