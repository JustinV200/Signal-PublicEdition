// The real TickForm over two Saves. A failed save must not turn the server's `saved` (what
// changed, removals too) into ticks: the next Save would sign away rights nobody touched.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { RoomsResult } from "../../../../../src/api/rooms";
import type { Outcome } from "../../../../../src/rooms/act/outcomeOf";
import { TickForm } from "../../../../../src/toolpages/comms/rooms/members/row/TickForm";

// The form's one state cell (the ticks) is kept between renders, and Save is pressed by hand.
const form = vi.hoisted(() => ({
  cells: [] as unknown[],
  line: "",
  press: () => {},
}));
vi.mock("react", async (original) => {
  const real = await original<Record<string, unknown>>();
  const useState = (first: unknown) => {
    if (!form.cells.length) form.cells.push(first);
    return [form.cells[0], (next: unknown) => (form.cells[0] = next)];
  };
  return { ...real, useState };
});
vi.mock("../../../../../src/rooms", async () => {
  const { outcomeOf } = await import("../../../../../src/rooms/act/outcomeOf");
  return {
    look: {},
    ActionLine: () => null,
    useRoomAction: () => ({
      isPending: false,
      run: async (call: () => Promise<RoomsResult>, options: Parameters<typeof outcomeOf>[1]) => {
        const outcome: Outcome | null = outcomeOf(await call(), options);
        form.line = outcome?.words ?? "";
      },
    }),
  };
});
vi.mock("../../../../../src/ui", () => ({
  Button: (props: { children: unknown; onClick(): void }) => {
    if (String(props.children) === "Save") form.press = props.onClick;
    return null;
  },
}));

const words = { invite: "Invite", settings: "Settings", shared_files: "Files", clear: "Clear" };
type Right = keyof typeof words;

const busy = (body: Record<string, unknown>): RoomsResult<{ also: string[] | null }> => ({
  kind: "refused",
  code: "busy",
  words: "The daemon is slow, so nothing was changed.",
  fix: "",
  command: "",
  body,
});

/** Draws the form and returns the ticked boxes' names. */
function draw(current: Right[], sent: Right[][], body: Record<string, unknown>): string[] {
  const html = renderToStaticMarkup(
    <TickForm
      legend=""
      words={words}
      current={current}
      saveLabel="Save"
      offReason={null}
      save={async (next) => {
        sent.push(next);
        return busy(body);
      }}
      onAlso={() => {}}
      onSaved={() => {}}
      onClose={() => {}}
    />,
  );
  return [...html.matchAll(/<input([^>]*)>([A-Z][a-z]+)/g)]
    .filter((match) => match[1].includes("checked"))
    .map((match) => match[2]);
}

describe("a tick form's failed save", () => {
  it.each<[string, Right[], Record<string, unknown>, Right[], string]>([
    [
      "grants, nothing saved",
      ["invite", "settings", "shared_files"],
      { saved: [], also: [] },
      ["settings", "shared_files"],
      "Not saved: The daemon is slow, so nothing was changed.",
    ],
    [
      "grants, a removal saved",
      ["invite", "settings"],
      { saved: ["shared_files"], also: [] },
      ["settings"],
      "Only part of this was saved. Changed: Files. Check their row, then Save again to finish.",
    ],
    [
      "powers, which send no `saved`",
      ["invite", "clear"],
      {},
      ["shared_files"],
      "Not saved: The daemon is slow, so nothing was changed.",
    ],
  ])("keeps what was ticked: %s", async (_name, ticked, body, heldAfter, line) => {
    form.cells = [ticked];
    const sent: Right[][] = [];
    draw(["settings", "shared_files"], sent, body);
    form.press();
    await new Promise((done) => setTimeout(done, 0));
    expect(form.line).toBe(line);
    // Read again after the failure: the boxes don't move, and Save again asks for the same.
    expect(draw(heldAfter, sent, body)).toEqual(ticked.map((right) => words[right]));
    form.press();
    expect(sent).toEqual([ticked, ticked]);
  });
});
