// The list: others' paths drawn whole and marked, a script with no `Open`, a page at a time,
// and no `NO FILES YET` for a list that couldn't be read.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { FilesPart, RoomFile, RoomHead } from "../../../../../src/api/rooms";
import { FilesList } from "../../../../../src/toolpages/comms/rooms/files";

const page = vi.hoisted(() => ({
  presses: new Map<string, () => void>(),
  isPending: false,
  ran: vi.fn(),
  opened: vi.fn(),
  shown: vi.fn(),
}));

vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomAction: () => ({
    isPending: page.isPending,
    outcome: null,
    lineRef: { current: null },
    run: async (call: () => Promise<object>, options: object) => {
      page.ran(options);
      return call();
    },
  }),
}));
vi.mock("../../../../../src/api/rooms", async (original) => ({
  ...(await original<object>()),
  openRoomFile: page.opened,
  showRoomFile: page.shown,
}));
// Each button is kept by its accessible name, so a test can press it.
vi.mock("../../../../../src/ui", async (original) => ({
  ...(await original<object>()),
  Button: (props: { children: unknown; ariaLabel?: string; onClick(): void }) => {
    if (props.ariaLabel) page.presses.set(props.ariaLabel, props.onClick);
    return <button aria-label={props.ariaLabel}>{String(props.children)}</button>;
  },
}));

const room = {
  id: "r1",
  standing: { state: "normal" },
  you: { key: "me" },
} as unknown as RoomHead;

const file = (path: string, over: Partial<RoomFile> = {}): RoomFile => ({
  path,
  size: 10,
  author: { key: "k", name: "Sam", keyShort: "AAAA", keyFull: "AAAA" },
  agent: null,
  version: "v",
  state: "synced",
  done: null,
  syncedAt: "2026-12-22T11:00:00Z",
  executable: false,
  conflict: false,
  note: null,
  ...over,
});

function draw(rows: RoomFile[], over: object = {}, isStale = false): string {
  const files = { rows, folder: null, unchecked: [], ...over } as unknown as FilesPart;
  return renderToStaticMarkup(
    <FilesList room={room} files={files} isStale={isStale} now={Date.now()} />,
  );
}

describe("the file list", () => {
  it("marks a hostile path, keeps it whole and isolated", () => {
    const path = `a/\u202Egnp  ${"x".repeat(400)}.exe`;
    const html = draw([file(path)]);
    expect(html).toContain("x".repeat(400));
    expect(html).not.toContain("\u202E");
    expect(html).toContain('<bdi dir="ltr"');
  });

  it("offers no Open for a script", () => {
    const html = draw([file("run.ps1", { executable: true })]);
    expect(html).not.toContain('aria-label="Open ');
    expect(html).toContain('aria-label="Show in folder run.ps1"');
    expect(html).toContain("script: opens only in its folder");
  });

  it("sends the pressed row's own path, once, and nothing by itself", () => {
    draw([file("a/one.md"), file("two  spaces.md")]);
    expect(page.opened).not.toHaveBeenCalled();
    page.presses.get("Show in folder a/one.md")!();
    expect(page.shown.mock.calls).toEqual([["r1", "a/one.md"]]);
    [...page.presses].find(([name]) => name.startsWith("Open two"))![1]();
    expect(page.opened).toHaveBeenLastCalledWith("r1", "two  spaces.md");
  });

  it("says it worked, and ignores a second press for a moment", async () => {
    vi.useFakeTimers();
    page.opened.mockClear();
    draw([file("a.md")]);
    const open = page.presses.get("Open a.md")!;
    open();
    await vi.advanceTimersByTimeAsync(100);
    open();
    expect(page.opened).toHaveBeenCalledTimes(1);
    expect(page.ran).toHaveBeenLastCalledWith({ lead: "Not opened", done: "Opened on this PC." });
    await vi.advanceTimersByTimeAsync(1_500);
    open();
    expect(page.opened).toHaveBeenCalledTimes(2);
    vi.useRealTimers();
  });

  it("takes no press while one is running", () => {
    page.isPending = true;
    page.shown.mockClear();
    draw([file("a.md")]);
    page.presses.get("Show in folder a.md")!();
    expect(page.shown).not.toHaveBeenCalled();
    page.isPending = false;
  });

  it.each<RoomFile["state"]>(["waiting", "syncing"])("offers neither while %s", (state) => {
    const html = draw([file("a.md", { state })]);
    expect(html).not.toContain("<button");
  });

  it("draws 200 of 1,200", () => {
    const html = draw(Array.from({ length: 1200 }, (_, i) => file(`f${i}`)));
    expect(html.match(/<li>/g)).toHaveLength(200);
    expect(html).toContain("Showing 200 of 1,200 files");
  });

  it.each<[string, object, boolean, boolean]>([
    ["a good empty read", {}, false, true],
    ["rows unread", { unchecked: ["rows"] }, false, false],
    ["a failed read", {}, true, false],
  ])("%s says NO FILES YET: %s", (_name, over, isStale, saysNone) => {
    expect(draw([], over, isStale).includes("NO FILES YET")).toBe(saysNone);
  });
});
