// The room's box as first drawn: its words per thread, and when it is off and why.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { RoomHead, RoomsListing, ThreadName } from "../../../../../src/api/rooms";
import { StoreProvider } from "../../../../../src/state";
import RoomComposer from "../../../../../src/toolpages/comms/rooms/composer";

const reads = vi.hoisted(() => ({ part: {} }));
vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomPart: () => reads.part,
}));

const render = (thread: ThreadName, blockedWhy: string | null = null, name = "Website project") =>
  renderToStaticMarkup(
    <StoreProvider loginKey={null}>
      <RoomComposer
        room={{ id: "r1", name, kind: "room", you: { canAct: {} } } as RoomHead}
        thread={thread}
        draftKey={`r1:${thread}`}
        blockedWhy={blockedWhy}
        ownerBlockedWhy={null}
        listing={{ rooms: [], dms: [] } as unknown as RoomsListing}
        unread={null}
        refreshList={() => {}}
        now={0}
      />
    </StoreProvider>,
  );

describe("RoomComposer", () => {
  it.each<[ThreadName, string, string]>([
    ["chat", "Message Website project…", "message to Website project"],
    ["agent", "Ask the room agent…", "message to the room agent"],
  ])("words the %s box, with no Stop & send", (thread, placeholder, label) => {
    reads.part = { data: null, error: null };
    const html = render(thread);
    expect(html).toContain(`placeholder="${placeholder}`);
    expect(html).toContain(`aria-label="${label}"`);
    expect(html).not.toContain("Stop &amp; send");
  });

  it.each<[ThreadName, string]>([
    ["chat", "To everyone in Website project"],
    ["agent", "To the room agent · everyone here sees it"],
  ])("says who the %s box reaches, and ties that to it", (thread, words) => {
    reads.part = { data: null, error: null };
    const html = render(thread);
    const id = /<div id="([^"]+)"/.exec(html)?.[1];
    expect(html).toContain(`aria-describedby="${id}"`);
    const line = html.slice(html.indexOf(`<div id="${id}"`)).split("</div>")[0];
    expect(line.replace(/<[^>]*>/g, "")).toBe(words);
  });

  const agentOff = { data: { enabled: false }, error: null };
  const notBuilt = { data: null, error: { code: "not_built", error: "Not available yet" } };
  const failed = { data: null, error: { code: "daemon_down", error: "no daemon" } };
  it.each<[string, ThreadName, object, string | null, string | null]>([
    ["cut off", "chat", {}, "You left this room", "You left this room"],
    ["agent off", "agent", agentOff, null, "The room agent is off here"],
    ["agent off, in Chat", "chat", agentOff, null, null],
    ["not built", "agent", notBuilt, null, "Not available yet"],
    ["a failed read", "agent", failed, null, null],
  ])("off reason: %s", (_, thread, part, blockedWhy, expected) => {
    reads.part = part;
    const html = render(thread, blockedWhy);
    const described = /<p id="[^"]+"[^>]*>([^<]*)<\/p>/.exec(html)?.[1] ?? null;
    expect(described).toBe(expected);
    expect(html.includes("aria-disabled")).toBe(expected !== null);
  });

  it("cleans a room name that holds hidden characters", () => {
    reads.part = { data: null, error: null };
    const html = render("chat", null, "Web\u202Esite pro\u200Bject\n\u25A0");
    expect(html).toContain('placeholder="Message Website project…');
  });
});
