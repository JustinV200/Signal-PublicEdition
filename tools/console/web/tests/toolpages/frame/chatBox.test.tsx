// The chat box's Send and placeholder: Send waits on an empty draft, is off with its
// reason when Main isn't running (the draft is kept), and the placeholder shortens
// on a narrow window. While the page shows its own box, this one says `Main` and takes
// no stray keys.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { AgentNode } from "../../../src/api";
import { StoreProvider } from "../../../src/state";
import { isStarterOnly } from "../../../src/ui";
import { ChatBox } from "../../../src/toolpages/frame/chat/ChatBox";
import {
  chatPlaceholder,
  sendLook,
  takesStrayKey,
} from "../../../src/toolpages/frame/chat/sendLook";

const main = (partial: Partial<AgentNode> = {}): AgentNode => ({
  id: "main-1",
  role: "main",
  name: "main",
  state: "idle",
  isLive: true,
  model: null,
  source: null,
  modelLabel: null,
  modelWhy: null,
  named: null,
  modelSwitch: null,
  costUsd: 0,
  ctxPct: null,
  progressPct: null,
  task: "",
  branch: null,
  error: "",
  queuedCount: 0,
  waitsTurn: false,
  activity: null,
  idleSince: null,
  pinned: false,
  unread: 0,
  mark: { state: "unmarked" },
  needsOwnerAt: null,
  subagents: [],
  ...partial,
});

const DOWN = { disabledReason: "Main isn't running · start it on Home", awaitsInput: false };

describe("chat box", () => {
  it.each([
    ["empty draft waits", main(), "  ", { quietReason: "type a message first", awaitsInput: true }],
    ["a typed draft sends", main(), "hello", { awaitsInput: false }],
    ["a busy Main still takes it", main({ state: "working" }), "hello", { awaitsInput: false }],
    ["Main stopped", main({ state: "stopped" }), "hello", DOWN],
    ["no Main at all", null, "", DOWN],
  ])("%s", (_, node, draft, look) => {
    expect(sendLook(node, draft)).toEqual(look);
  });

  const STARTER = "About analysis run 7: ";
  const WAITS = { disabledReason: "type your question after the colon", awaitsInput: true };
  it.each([
    ["starter only", STARTER, STARTER, true, WAITS],
    ["starter with trailing space trimmed", STARTER.trim(), STARTER, true, WAITS],
    ["starter plus text", `${STARTER}why?`, STARTER, false, { awaitsInput: false }],
    ["empty draft", "", STARTER, false, { quietReason: "type a message first", awaitsInput: true }],
    ["no starter", STARTER, null, false, { awaitsInput: false }],
  ])("starter: %s", (_, draft, starter, only, look) => {
    expect(isStarterOnly(draft, starter)).toBe(only);
    expect(sendLook(main(), draft, starter)).toEqual(look);
  });

  it.each([
    ["a room is open", true, false],
    ["any other page", false, true],
  ])("a key typed outside a field, %s", (_, hasOwnBox, takes) => {
    const key = { key: "H", ctrlKey: false, metaKey: false, altKey: false };
    expect(takesStrayKey(hasOwnBox, key, "BODY")).toBe(takes);
  });

  it.each([
    [true, "Main"],
    [false, "Rooms"],
  ])("with its own box on the page %s, the chip says %s", (hasOwnBox, chip) => {
    const html = renderToStaticMarkup(
      <StoreProvider loginKey={null}>
        <ChatBox tool="rooms" name="Rooms" hasOwnBox={hasOwnBox} />
      </StoreProvider>,
    );
    expect(html).toContain(`>${chip}</span>`);
  });

  it("shortens the placeholder when narrow", () => {
    expect(chatPlaceholder("Usage", false)).toBe("Ask Main about Usage…");
    expect(chatPlaceholder("Usage", true)).toBe("Ask Main…");
  });
});
