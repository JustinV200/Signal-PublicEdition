// The room mark's parser: whatever the daemon sends, only an explicit `room_mark: null` reads as
// unmarked. The flag's time is kept exactly as sent.
import { describe, expect, it } from "vitest";
import { mayHoldRoomText, parseNeedsOwnerAt, parseRoomMark, parseTree } from "../../../src/api";

const ROOM = "7f3a".repeat(16);
const AT = "2026-12-21 14:02:03";
const marked = { state: "marked", cause: "room_text", room: ROOM, via: null, at: AT };
const unsure = { state: "unsure" };
const raw = { cause: "room_text", room: ROOM, via: null, at: AT };

describe("parseRoomMark", () => {
  it.each<[string, object, object]>([
    ["no key", {}, unsure],
    ["null", { room_mark: null }, { state: "unmarked" }],
    ["undefined", { room_mark: undefined }, unsure],
    ["false", { room_mark: false }, unsure],
    ["0", { room_mark: 0 }, unsure],
    ["an empty string", { room_mark: "" }, unsure],
    ["a list", { room_mark: [] }, unsure],
    ["an empty object", { room_mark: {} }, unsure],
    ["room_text", { room_mark: raw }, marked],
    [
      "another agent",
      { room_mark: { ...raw, cause: "agent", via: "s-1a2b" } },
      { ...marked, cause: "agent", via: "s-1a2b" },
    ],
    [
      "unknown history",
      { room_mark: { cause: "unknown_history", at: AT } },
      { state: "unknown_history", at: AT },
    ],
    ["damaged", { room_mark: { ...raw, cause: "damaged" } }, unsure],
    ["the wrong case", { room_mark: { ...raw, cause: "ROOM_TEXT" } }, unsure],
    ["a list as cause", { room_mark: { ...raw, cause: ["room_text"] } }, unsure],
    ["a bad room", { room_mark: { ...raw, room: "7F3A".repeat(16) } }, { ...marked, room: null }],
    ["a bad via", { room_mark: { ...raw, via: "a b" } }, marked],
    ["a number as time", { room_mark: { ...raw, at: 5 } }, { ...marked, at: null }],
    ["a huge time", { room_mark: { ...raw, at: "1".repeat(41) } }, { ...marked, at: null }],
  ])("reads %s", (_name, node, mark) => {
    expect(parseRoomMark(node as Record<string, unknown>)).toEqual(mark);
  });

  it("is on every tree node, and only marked or unsure may hold room text", () => {
    const tree = parseTree({
      tree: {
        main: { id: "main-1", room_mark: null },
        managers: [
          { id: "old" },
          { id: "lost", room_mark: { cause: "unknown_history" }, needs_owner_at: AT },
          { id: "told", room_mark: raw },
        ],
      },
    });
    const nodes = [tree.main!, ...tree.managers];
    expect(nodes.map((node) => mayHoldRoomText(node.mark))).toEqual([false, true, false, true]);
    expect(nodes.map((node) => node.needsOwnerAt)).toEqual([null, null, AT, null]);
  });
});

describe("parseNeedsOwnerAt", () => {
  it.each<[string, object, string | null]>([
    ["no key", {}, null],
    ["null", { needs_owner_at: null }, null],
    ["odd spacing, kept", { needs_owner_at: ` ${AT}  ` }, ` ${AT}  `],
    ["an empty string", { needs_owner_at: "" }, ""],
    ["a number", { needs_owner_at: 5 }, ""],
    ["false", { needs_owner_at: false }, ""],
    ["too long", { needs_owner_at: "1".repeat(65) }, ""],
  ])("reads %s", (_name, node, at) => {
    expect(parseNeedsOwnerAt(node as Record<string, unknown>)).toBe(at);
  });
});
