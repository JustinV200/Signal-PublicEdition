// The composer's key table and when typing opens or closes the `/` menu.
import { describe, expect, it } from "vitest";
import { composerKey } from "../../../../src/shell/home/composer/composerKeys";
import type { KeyContext } from "../../../../src/shell/home/composer/composerKeys";
import { CLOSED_MENU, menuAfterEdit } from "../../../../src/shell/home/composer/menu/useMenu";
import type { MenuState } from "../../../../src/shell/home/composer/menu/useMenu";

const base: KeyContext = {
  key: "Enter",
  shiftKey: false,
  isComposing: false,
  menuOpen: false,
  inList: false,
};

describe("composerKey", () => {
  it.each([
    // The u01 regression: Enter while an input method is composing must not send.
    [{ isComposing: true }, null],
    [{ key: "Process" }, null],
    [{}, "send"],
    [{ shiftKey: true }, null],
    [{ menuOpen: true }, "menuPick"],
    [{ key: "ArrowUp" }, "recallOlder"],
    [{ key: "ArrowUp", menuOpen: true }, "menuPrev"],
    [{ key: "Escape", menuOpen: true }, "menuClose"],
    [{ key: "s", menuOpen: true, inList: true }, { jump: "s" }],
    [{ key: "s", menuOpen: true }, null],
    [{ key: "Tab", menuOpen: true, inList: true }, "menuClose"],
    [{ key: "Tab", menuOpen: true }, null],
  ] as [Partial<KeyContext>, unknown][])("%j gives %j", (change, expected) => {
    expect(composerKey({ ...base, ...change })).toEqual(expected);
  });
});

describe("menuAfterEdit", () => {
  const open = (kind: MenuState["kind"]): MenuState => ({ ...CLOSED_MENU, kind });
  const dismissed: MenuState = { ...CLOSED_MENU, dismissed: true };
  it.each([
    ["/", CLOSED_MENU, "slash", false],
    ["/re", open("slash"), "slash", false],
    ["/re ", open("slash"), null, false],
    ["", open("slash"), null, false],
    ["/rev", dismissed, null, true],
    ["", dismissed, null, false],
    ["/model o", open("models"), "models", false],
    ["/model opus x", open("models"), null, false],
  ])("%j", (draft, before, kind, isDismissed) => {
    const after = menuAfterEdit(draft, before);
    expect([after.kind, after.dismissed]).toEqual([kind, isDismissed]);
  });
});
