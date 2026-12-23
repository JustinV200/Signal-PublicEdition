// Leaving: what each standing and role is offered, and what Leave sends. The real section and
// form, drawn to markup; their buttons are pressed by hand.
import type { ComponentProps } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { RoomHead, SettingsPart } from "../../../../../src/api/rooms";
import { RoomSection } from "../../../../../src/toolpages/comms/rooms/settings/room";

const page = vi.hoisted(() => ({
  cells: [] as unknown[],
  next: 0,
  presses: new Map<string, () => void>(),
  radios: [] as (() => void)[],
  sent: vi.fn(),
  closed: vi.fn(),
  open: "r1",
}));

// The form's state is kept between draws, one cell per useState call.
vi.mock("react", async (original) => {
  const real = await original<Record<string, unknown>>();
  const useState = (first: unknown) => {
    const at = page.next++;
    if (at >= page.cells.length) page.cells.push(first);
    return [page.cells[at], (value: unknown) => (page.cells[at] = value)];
  };
  return { ...real, useState };
});
vi.mock("react/jsx-dev-runtime", async (original) => {
  const real = await original<Record<string, (...args: unknown[]) => unknown>>();
  const jsxDEV = (type: unknown, props: Record<string, unknown>, ...rest: unknown[]) => {
    if (type === "input" && props.type === "radio") page.radios.push(props.onChange as () => void);
    return real.jsxDEV(type, props, ...rest);
  };
  return { ...real, jsxDEV };
});
vi.mock("../../../../../src/ui", async (original) => ({
  ...(await original<object>()),
  Button: (props: { children: unknown; onClick(): void }) => {
    page.presses.set(String(props.children), props.onClick);
    return <button>{String(props.children)}</button>;
  },
}));
vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  refreshRoom: () => {},
  useRoomAction: () => ({
    isPending: false,
    outcome: null,
    lineRef: { current: null },
    run: async (call: () => Promise<{ kind: string }>) => {
      const result = await call();
      return result.kind === "done" ? result : null;
    },
  }),
}));
vi.mock("../../../../../src/api/rooms", async (original) => ({
  ...(await original<object>()),
  leaveRoom: async (room: string, body: { deleteCopy: boolean }) => {
    page.sent(room, body);
    return { kind: "done", deleted: body.deleteCopy, words: "", also: [] };
  },
  endRoom: vi.fn(),
  changeSetting: vi.fn(),
}));
vi.mock("../../../../../src/toolpages/comms/rooms/nav", () => ({
  closeRoomForGood: page.closed,
  currentPlace: () => ({ kind: "room", room: page.open }),
  takeFocus: () => false,
  useNav: () => ({ focus: null }),
}));

const settings = { data: { name: "Ops", unchecked: [] } as unknown as SettingsPart, error: null };

function draw(standing: string, role: string | null = "member"): string {
  page.next = 0;
  page.presses.clear();
  page.radios.length = 0;
  const room = {
    id: "r1",
    standing: { state: standing },
    folder: "C:\\Rooms\\Ops",
    you: { role, canAct: { settings: false } },
  } as unknown as RoomHead;
  const props = { room, settings, refreshList: () => {}, blockedWhy: null } as unknown;
  return renderToStaticMarkup(<RoomSection {...(props as ComponentProps<typeof RoomSection>)} />);
}

const settle = () => new Promise((done) => setTimeout(done, 0));

beforeEach(() => {
  page.cells = [];
  page.sent.mockClear();
  page.closed.mockClear();
});

describe("leaving a room", () => {
  it.each<[string, string | null, boolean, string]>([
    ["normal", "member", true, "Keep your copy"],
    ["no_link", "manager", true, "Keep your copy"],
    ["unknown", null, true, "Couldn&#x27;t check if you&#x27;re still in this room"],
    ["normal", "owner", false, "You&#x27;re the owner"],
    ["removed", null, false, "If you kept your copy"],
    ["ended", "owner", false, "You&#x27;re already out of this room"],
  ])("standing %s as %s: Leave offered %s", (standing, role, isOffered, words) => {
    const html = draw(standing, role);
    expect(page.presses.has("Leave")).toBe(isOffered);
    expect(html).toContain(words);
    expect(page.presses.has("End room")).toBe(standing === "normal" && role === "owner");
  });

  it("asks before leaving with the copy kept, then sends that", async () => {
    draw("normal");
    page.presses.get("Leave")!();
    expect(page.sent).not.toHaveBeenCalled();
    draw("normal");
    page.presses.get("Leave and keep copy")!();
    await settle();
    expect(page.sent).toHaveBeenCalledWith("r1", { deleteCopy: false });
    expect(page.closed).not.toHaveBeenCalled();
  });

  it.each([
    ["the room that was left", "r1", true],
    ["another room opened meanwhile", "r2", false],
  ])("says what deleting loses; open is %s", async (_name, open, isClosed) => {
    page.open = open;
    draw("normal");
    page.radios[1]();
    const html = draw("normal");
    expect(html).toContain("including changes that haven&#x27;t synced yet");
    expect(html).toContain("can&#x27;t be undone");
    page.presses.get("Leave and delete copy")!();
    await settle();
    expect(page.sent).toHaveBeenCalledWith("r1", { deleteCopy: true });
    expect(page.closed.mock.calls).toEqual(isClosed ? [["r1"]] : []);
  });
});
