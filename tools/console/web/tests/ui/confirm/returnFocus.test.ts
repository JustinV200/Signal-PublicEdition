// The A3-02 regression: after a question closes, focus finds its opener again, because the
// opener that returns is a new node (found by tag and words in the nearest ancestor still there).
import { expect, it } from "vitest";
import { findOpener } from "../../../src/ui/confirm/returnFocus";

const button = (textContent: string) => ({ tagName: "BUTTON", textContent });
const scope = (isConnected: boolean, children: object[]) =>
  ({ isConnected, querySelectorAll: () => children }) as unknown as Element;

const cancel = button("Cancel");
const opener = (ancestors: Element[]) => ({ tag: "BUTTON", text: "Cancel", ancestors });

it.each([
  ["parent still there", [scope(true, [button("Details"), cancel])], cancel],
  ["parent gone, grandparent there", [scope(false, []), scope(true, [cancel])], cancel],
  ["no ancestor on the page", [scope(false, []), scope(false, [])], null],
  ["opener now reads Working…", [scope(true, [button("Working…")])], null],
])("focus goes back to the opener: %s", (_name, ancestors, expected) => {
  expect(findOpener(opener(ancestors))).toBe(expected);
});
