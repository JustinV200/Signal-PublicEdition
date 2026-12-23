// Enter in the `/` menu: a greyed row typed in full takes no Enter (A2-02), and with no
// match at all Enter still falls through to Send.
import { describe, expect, it, vi } from "vitest";
import type { KeyboardEvent } from "react";
import {
  bestKey,
  pickableKeys,
  slashGroups,
} from "../../../../src/shell/home/composer/items/menuItems";
import { handleListKey } from "../../../../src/shell/home/composer/menu/listKeys";
import { agentIn, ROWS } from "./fixture";

const UNSUPPORTED_CONTEXT = ROWS.map((row) =>
  row.name === "context"
    ? { ...row, supported: false, reason: "Agent 'codex' can't do /context." }
    : row,
);

/** A plain Enter keydown. */
function enter(): KeyboardEvent {
  return {
    key: "Enter",
    shiftKey: false,
    ctrlKey: false,
    metaKey: false,
    altKey: false,
    nativeEvent: { isComposing: false },
    preventDefault: vi.fn(),
    stopPropagation: vi.fn(),
  } as unknown as KeyboardEvent;
}

describe("handleListKey: Enter in the / menu", () => {
  it.each([
    ["a greyed /stop", ROWS, "stop", null],
    ["an unsupported /context (not /compact)", UNSUPPORTED_CONTEXT, "context", null],
    ["no match at all", ROWS, "zzz", "send"],
  ])("%s", (_name, rows, query, expected) => {
    const groups = slashGroups(rows, query, agentIn("idle"), "Main");
    const pick = vi.fn();
    const move = handleListKey(enter(), {
      kind: "slash",
      groups,
      selected: bestKey(groups),
      keys: pickableKeys(groups),
      inList: false,
      query,
      select: vi.fn(),
      pick,
      close: vi.fn(),
      focusBox: vi.fn(),
    });
    expect(move).toBe(expected);
    expect(pick).not.toHaveBeenCalled();
  });

  it("Enter on a row that opens a review hands that row to pick", () => {
    const act = { words: "Not approved: review", run: vi.fn() };
    const [group] = slashGroups(ROWS, "code-review", agentIn("idle"), "Main");
    const groups = [{ ...group, items: group.items.map((item) => ({ ...item, act })) }];
    const pick = vi.fn();
    handleListKey(enter(), {
      kind: "slash",
      groups,
      selected: bestKey(groups),
      keys: pickableKeys(groups),
      inList: false,
      query: "code-review",
      select: vi.fn(),
      pick,
      close: vi.fn(),
      focusBox: vi.fn(),
    });
    expect(pick).toHaveBeenCalledWith(expect.objectContaining({ name: "code-review", act }));
  });
});
