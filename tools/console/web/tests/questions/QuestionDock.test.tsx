// The dock with an own and a room question waiting: the own one is on screen
// whichever came first, both dialogs stay mounted (so picks survive), and the
// live region names the one that arrived last.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { parseServerEvent } from "../../src/api/parse";
import { QuestionDock } from "../../src/questions/QuestionDock";
import { makeSheetGuard } from "../../src/questions/swapGuard";
import { initialState, reduce } from "../../src/state";
import type { AppState } from "../../src/state";

const store = vi.hoisted(() => ({ state: null as unknown }));
vi.mock("../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ state: store.state, dispatch: () => {} }),
}));

/** The state after these questions arrive in order; a `room-` one is a room's. */
function arrive(ids: string[], isHidden: boolean): AppState {
  const state = ids.reduce((before, id) => {
    const data = {
      id,
      agent: id,
      asker: `asker of ${id}`,
      at: new Date().toISOString(),
      ...(id.startsWith("room") && { room: "c0de" }),
      questions: [{ question: `Text of ${id}?` }],
    };
    const event = parseServerEvent("question", JSON.stringify(data));
    return reduce(before, { type: "server", event: event!, now: Date.now() });
  }, initialState);
  return { ...state, questions: { ...state.questions, isHidden } };
}

function render(ids: string[], isHidden = false, placement: "desk" | "phone" = "desk"): string {
  store.state = arrive(ids, isHidden);
  return renderToStaticMarkup(
    <QuestionDock placement={placement} guard={makeSheetGuard()} onShowAgent={() => {}} />,
  );
}

describe("QuestionDock", () => {
  it.each([
    [["room-1", "own-1"], "asker of own-1"],
    [["own-1", "room-1"], "the room agent"],
  ])("opens the own question of %j and announces %s", (ids, newest) => {
    const html = render(ids);
    expect(html).toContain(`Question from ${newest} (2 waiting)</p>`);
    const dialogs = html.split("<dialog").slice(1);
    expect(dialogs.map((dialog) => dialog.startsWith(' open=""'))).toEqual([true, false]);
    expect(dialogs[0]).toContain("Text of own-1?");
    expect(dialogs[0]).toContain("1 of 2");
  });

  it.each([
    ["phone", "room-1", false],
    ["desk", "room-1", true],
    ["phone", "own-1", true],
  ] as const)("on the %s, %s arrives open: %s", (placement, id, isOpen) => {
    const html = render([id], false, placement);
    expect(html.includes("<dialog open")).toBe(isOpen);
    expect(html.includes(">Show<")).toBe(!isOpen);
    // Strip or not, the arrival is announced.
    expect(html).toContain('role="status" class="sr-only">Question from');
  });

  it("while hidden counts both and words a lone room question as the room agent's", () => {
    const both = render(["room-1", "own-1"], true);
    expect(both).toContain("2 questions wait");
    expect(both).not.toContain("<dialog open");
    expect(render(["room-1"], true)).toContain("1 question from the room agent waits");
  });
});
