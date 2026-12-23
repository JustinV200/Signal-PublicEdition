// What the chat says around its log: an empty thread never claims more than this PC knows,
// typing shows only where presence can be trusted, and your @names are the daemon's.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { RoomHead } from "../../../src/api/rooms";
import { ChatThread } from "../../../src/rooms/chat/ChatThread";
import { yourLabels } from "../../../src/rooms/chat/yourLabels";

const held = vi.hoisted(() => ({
  error: null as { error: string } | null,
  headError: null as { error: string } | null,
}));
const partAsked = vi.hoisted(() => vi.fn());

vi.mock("../../../src/state", () => ({ useStore: () => ({ dispatch: () => {} }) }));
vi.mock("../../../src/rooms/live/useRoomReads", () => ({
  useRoomHead: () => ({ data: null, error: held.headError }),
  useRoomPart: (_room: string, part: string | null) => {
    partAsked(part);
    return { data: null, error: null };
  },
}));
vi.mock("../../../src/rooms/thread/data/useThread", async () => {
  const { NOT_READ } = await import("../../../src/rooms/thread/data/threadStore");
  return {
    useThread: () => ({
      view: { ...NOT_READ, messages: [], error: held.error },
      refresh: () => {},
      showEarlier: () => {},
    }),
  };
});
// Someone is typing wherever the chat lets the line show.
vi.mock("../../../src/rooms/chat/useTyping", () => ({
  useTyping: (_room: string, _you: string, canShow: boolean) => ({
    said: "",
    people: canShow
      ? [{ key: "s", name: "Sam Reyes", keyShort: "5B0D E4A8", keyFull: "5B0D E4A8" }]
      : [],
  }),
}));

const room = (over: Partial<RoomHead>) =>
  ({
    id: "r",
    kind: "room",
    you: { key: "you" },
    standing: { state: "normal" },
    syncing: false,
    lastSynced: "2026-12-22T10:00:00.000Z",
    unchecked: [],
    ...over,
  }) as unknown as RoomHead;

function draw(over: Partial<RoomHead>) {
  held.error = null;
  return renderToStaticMarkup(<ChatThread room={room(over)} unread={null} now={0} />);
}

const BEHIND = "Older messages may not have reached this PC.";

describe("ChatThread", () => {
  it.each<[string, Partial<RoomHead>, string]>([
    ["all is well", {}, "Everyone in the room sees what you write here."],
    ["a DM", { kind: "dm" }, "Only the two of you see what you write here."],
    [
      "nothing can be written",
      { standing: { state: "removed", at: null } },
      "Nothing was written here, or it never reached this PC.",
    ],
    ["still syncing", { syncing: true }, BEHIND],
    ["never synced", { lastSynced: null }, BEHIND],
    ["sync not checked", { unchecked: ["syncing"] }, BEHIND],
    ["last sync not checked", { unchecked: ["lastSynced"] }, BEHIND],
  ])("an empty thread when %s", (_name, over, line) => {
    expect(draw(over)).toContain(line);
  });

  it("asks a DM for no member list", () => {
    partAsked.mockClear();
    draw({ kind: "dm" });
    expect(partAsked).toHaveBeenCalledWith(null);
  });

  it("shows typing only with presence and a good read, key first", () => {
    const html = draw({});
    expect(html).toContain("1 typing");
    expect(html.indexOf("5B0D E4A8")).toBeLessThan(html.indexOf("Sam Reyes"));
    expect(draw({ standing: { state: "no_link", lastSynced: null } })).not.toContain("1 typing");

    held.error = { error: "down" };
    const stale = renderToStaticMarkup(<ChatThread room={room({})} unread={null} now={0} />);
    expect(stale).not.toContain("1 typing");

    held.error = null;
    held.headError = { error: "down" };
    const notUpdating = renderToStaticMarkup(<ChatThread room={room({})} unread={null} now={0} />);
    expect(notUpdating).not.toContain("1 typing");
    held.headError = null;
  });
});

describe("yourLabels", () => {
  const keyFull = "5B0D E4A8 9C11 02FF";

  it.each<[string, { name: string | null; keyFull: string } | undefined, string[]]>([
    ["no member list", undefined, []],
    ["two names", { name: " Ali  Khan ", keyFull }, ["AliKhan", "Ali", "5B0D", "5B0D-E4A8"]],
    ["one name", { name: "Ali", keyFull }, ["Ali", "5B0D", "5B0D-E4A8"]],
    ["no name", { name: null, keyFull }, ["5B0D", "5B0D-E4A8"]],
    ["no key", { name: "Ali", keyFull: "" }, ["Ali"]],
  ])("with %s", (_name, member, labels) => {
    expect(yourLabels(member)).toEqual(labels);
  });
});
