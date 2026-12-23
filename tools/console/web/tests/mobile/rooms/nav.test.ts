// The history entries behind Back (room, list, previous tab), and the end a following tab keeps
// when the keyboard resizes the page.
import { describe, expect, it } from "vitest";
import { placeOf, stateOf } from "../../../src/mobile/nav/place";
import { keepEnd } from "../../../src/mobile/shell/keepEnd";

const ROOM = "ab".repeat(32);

describe("placeOf", () => {
  it("reads back each entry from a chat to an open room", () => {
    const places = [
      { tab: "chat", room: null },
      { tab: "rooms", room: null },
      { tab: "rooms", room: ROOM },
    ] as const;
    for (const place of places) expect(placeOf(stateOf(place))).toEqual(place);
  });

  it.each<[string, unknown, string]>([
    ["no state", null, "home"],
    ["a short id", { mobileTab: "rooms", mobileRoom: "ab" }, "rooms"],
    ["an id that isn't text", { mobileTab: "rooms", mobileRoom: 7 }, "rooms"],
    ["a room on another tab", { mobileTab: "chat", mobileRoom: ROOM }, "chat"],
  ])("opens no room for %s", (_name, state, tab) => {
    expect(placeOf(state)).toEqual({ tab, room: null });
  });
});

describe("keepEnd", () => {
  it.each<[string, number, number]>([
    ["was at the end", 600, 1000],
    ["was reading further up", 200, 200],
  ])("when the reader %s", (_name, scrollTop, after) => {
    // 400 pixels tall before the keyboard shrank it, over 1000 of content.
    const box = { scrollTop, scrollHeight: 1000 };
    keepEnd(box, 400);
    expect(box.scrollTop).toBe(after);
  });
});
