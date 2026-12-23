// The held deletes: what each answer sends and says, and when neither can be given. The real
// card, drawn to markup; its buttons are pressed by hand.
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { FilesPart, RoomHead } from "../../../../../src/api/rooms";
import type { PartView } from "../../../../../src/rooms";
import { HeldDeletes } from "../../../../../src/toolpages/comms/rooms/files/HeldDeletes";

const page = vi.hoisted(() => ({
  cells: [] as unknown[],
  next: 0,
  presses: new Map<string, (() => void) | null>(),
  sent: vi.fn(),
  asked: vi.fn(),
}));

// State is kept between draws, one cell per useState call.
vi.mock("react", async (original) => {
  const useState = (first: unknown) => {
    const at = page.next++;
    if (at >= page.cells.length) page.cells.push(first);
    return [page.cells[at], (value: unknown) => (page.cells[at] = value)];
  };
  return { ...(await original<object>()), useState };
});
vi.mock("../../../../../src/ui", async (original) => ({
  ...(await original<object>()),
  Button: (props: { children: unknown; offReason?: string; onClick(): void }) => {
    page.presses.set(String(props.children), props.offReason ? null : props.onClick);
    return <button>{String(props.children)}</button>;
  },
}));
vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  refreshRoom: () => {},
  ActionLine: () => null,
  useRoomAction: () => ({
    isPending: false,
    clear: () => {},
    run: (call: () => Promise<object>) => call(),
  }),
}));
vi.mock("../../../../../src/api/rooms", async (original) => ({
  ...(await original<object>()),
  sendDeletes: async (room: string, count: number) => {
    page.sent(room, count);
    return { kind: "done", sent: 2, held: 1 };
  },
  restoreDeletes: async (room: string) => {
    page.asked(room);
    return { kind: "done", restored: 3 };
  },
}));

const DELETE = "Delete for everyone…";
const ASK = "Ask for them back";
const files = (over: object = {}, error: unknown = null) =>
  ({
    data: { heldDeletes: { count: 3, sample: ["a.txt"] }, unchecked: [], ...over },
    error,
  }) as unknown as PartView<FilesPart>;

function draw(view = files(), standing = "normal", blockedWhy: string | null = null): string {
  page.next = 0;
  page.presses.clear();
  const room = { id: "r1", standing: { state: standing } } as unknown as RoomHead;
  return renderToStaticMarkup(<HeldDeletes room={room} files={view} blockedWhy={blockedWhy} />);
}

const settle = () => new Promise((done) => setTimeout(done, 0));

beforeEach(() => {
  page.cells = [];
  vi.clearAllMocks();
});

describe("held deletes", () => {
  it("sends the count on screen and says what still waits", async () => {
    expect(draw()).toContain("and 2 more");
    page.presses.get(DELETE)!();
    await settle();
    expect(page.sent).toHaveBeenCalledWith("r1", 3);
    expect(draw()).toContain("2 of 3 deleted. 1 still wait for your OK.");
  });

  it("asks for them back without saying they are back", async () => {
    draw();
    page.presses.get(ASK)!();
    await settle();
    expect(page.asked).toHaveBeenCalledWith("r1");
    // The list clears, and the result stays.
    const html = draw(files({ heldDeletes: null }));
    expect(html).toContain("Asked other members for 3 files.");
    expect(html).toContain("only when a member who has it is online");
    expect(html).not.toContain("disappeared");
  });

  it.each<[string, Parameters<typeof draw>, boolean, boolean]>([
    ["no link", [files(), "no_link", "no link"], true, false],
    ["old data", [files({}, { error: "no" })], false, false],
    ["removed", [files(), "removed"], false, false],
  ])("%s", (_name, args, canAsk, canDelete) => {
    draw(...args);
    expect(Boolean(page.presses.get(ASK))).toBe(canAsk);
    expect(Boolean(page.presses.get(DELETE))).toBe(canDelete);
  });

  it("says it couldn't check, with no button that answers", () => {
    const html = draw(files({ unchecked: ["heldDeletes"] }));
    expect(html).toContain("Couldn&#x27;t check for deletes on hold.");
    expect([...page.presses.keys()]).toEqual(["Check again"]);
  });

  it("holds both answers when the list changes under the pointer", () => {
    draw();
    const changed = files({ heldDeletes: { count: 4, sample: ["a.txt"] } });
    draw(changed);
    expect(draw(changed)).toContain("The list changed; look again.");
    expect(page.presses.get(DELETE)).toBeNull();
    expect(page.presses.get(ASK)).toBeNull();
  });
});
