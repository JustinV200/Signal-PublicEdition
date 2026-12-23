// Waiting shares: Share stays off until the file was seen or saved, a changed file drops the
// look, and an agent's file name stays text. The real components, drawn to markup.
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ShareReview } from "../../../../src/api/rooms";
import type { RoomAction } from "../../../../src/rooms";
import { named } from "../../../../src/toolpages/comms/rooms/shares/named";
import { ShareLook } from "../../../../src/toolpages/comms/rooms/shares/ShareLook";
import { ShareRow } from "../../../../src/toolpages/comms/rooms/shares/ShareRow";

const page = vi.hoisted(() => ({
  cells: [] as unknown[],
  next: 0,
  effects: [] as (() => unknown)[],
  presses: new Map<string, (() => void) | null>(),
  said: [] as string[],
  allow: vi.fn(),
  file: vi.fn(),
}));

// State is kept between draws, one cell per useState call; effects are run by hand.
vi.mock("react", async (original) => ({
  ...(await original<object>()),
  useState: (first: unknown) => {
    const at = page.next++;
    if (at >= page.cells.length) page.cells.push(first);
    return [page.cells[at], (value: unknown) => (page.cells[at] = value)];
  },
  useEffect: (effect: () => unknown) => void page.effects.push(effect),
}));
vi.mock("../../../../src/ui", async (original) => ({
  ...(await original<object>()),
  Button: (props: { children: unknown; offReason?: string; onClick(): void }) => {
    page.presses.set(String(props.children), props.offReason ? null : props.onClick);
    return <button>{String(props.children)}</button>;
  },
}));
const action = vi.hoisted(() => () => ({
  isPending: false,
  run: async (call: () => Promise<{ kind: string; words?: string }>) => {
    const result = await call();
    if (result.kind === "done") return result;
    page.said.push(result.words ?? "");
    return null;
  },
}));
vi.mock("../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  refreshRoom: () => {},
  ActionLine: () => null,
  useRoomAction: action,
}));
vi.mock("../../../../src/api/rooms", async (original) => ({
  ...(await original<object>()),
  allowShare: page.allow,
  getShareFile: page.file,
}));

const SHARE = "Share with the room…";
const review = (over: Partial<ShareReview> = {}): ShareReview => ({
  id: "s1",
  name: "notes.txt",
  source: "docs/notes.txt",
  repo: "r1",
  branch: "main",
  agent: "Sam's agent",
  size: 5,
  why: "setting",
  askedAt: "2026-12-22T10:00:00Z",
  sha256: "a".repeat(64),
  text: "hello",
  ...over,
});
const give = action() as unknown as RoomAction;
const drop = vi.fn();

function draw(shown: ShareReview): string {
  page.next = 0;
  page.effects = [];
  page.presses.clear();
  return renderToStaticMarkup(
    <ShareLook
      room="room"
      review={shown}
      blockedWhy={null}
      give={give}
      isGiving={false}
      onGive={() => {}}
      onDrop={drop}
    />,
  );
}

function drawRow(share: ShareReview, refusing: string | null): string {
  page.next = 0;
  page.presses.clear();
  return renderToStaticMarkup(
    <ShareRow
      room="room"
      share={share}
      repoName={null}
      now={0}
      blockedWhy={null}
      give={give}
      giving=""
      onGive={() => {}}
      refusing={refusing}
      onRefuse={() => {}}
    />,
  );
}

const settle = () => vi.advanceTimersByTimeAsync(0);

beforeEach(() => {
  vi.useFakeTimers();
  page.cells = [];
  page.said = [];
  vi.clearAllMocks();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("waiting shares", () => {
  it("holds Share until the text has been on screen a moment", async () => {
    draw(review());
    expect(page.presses.get(SHARE)).toBeNull();
    page.effects.forEach((effect) => effect());
    await vi.advanceTimersByTimeAsync(1_000);
    draw(review());
    expect(page.presses.get(SHARE)).toBeNull();
    page.effects.forEach((effect) => effect());
    await vi.advanceTimersByTimeAsync(1_500);
    draw(review());
    expect(page.presses.get(SHARE)).not.toBeNull();
  });

  it("holds Share on a file that can't be shown until a copy is saved", async () => {
    const binary = review({ text: null });
    vi.stubGlobal("document", { createElement: () => ({ click: () => {} }) });
    page.file.mockRejectedValueOnce(new Error("cut off")).mockResolvedValue(new Blob(["x"]));
    for (const isSaved of [false, true]) {
      draw(binary);
      expect(page.presses.get(SHARE)).toBeNull();
      page.presses.get("Save a copy")!();
      await settle();
      draw(binary);
      expect(page.presses.get(SHARE) !== null).toBe(isSaved);
    }
    expect(page.said).toEqual(["cut off"]);
  });

  it("drops the look when the file is no longer the one shown", async () => {
    page.allow.mockResolvedValue({ kind: "refused", code: "changed_meanwhile", words: "x" });
    page.cells = [true]; // already seen
    draw(review());
    page.presses.get(SHARE)!();
    await settle();
    expect(page.allow).toHaveBeenCalledWith("room", "s1", "a".repeat(64));
    expect(drop).toHaveBeenCalled();
    expect(page.said).toEqual(["Something changed since you looked. Look again."]);
  });

  it("turns Don't share off while a refusal is out, and names the file in its line", () => {
    const html = drawRow(review(), "another");
    expect(page.presses.get("Don't share")).toBeNull();
    expect(html).toContain("waiting for the last answer");
    drawRow(review(), null);
    expect(page.presses.get("Don't share")).not.toBeNull();
    const ended = { ...give, outcome: { words: "Refused." } } as RoomAction;
    expect(named(ended, "notes.txt").outcome?.words).toBe("\u2068notes.txt\u2069: Refused.");
  });

  it("draws an agent's file name as text, hidden characters spelled out", () => {
    const html = drawRow(review({ name: "<img src=x>\u202Etxt.exe" }), null);
    expect(html).not.toContain("<img");
    expect(html).toContain("&lt;img src=x&gt;&lt;U+202E&gt;txt.exe");
  });
});
