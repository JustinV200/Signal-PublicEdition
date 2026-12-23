// The in-place question's keys: y says yes, n and Escape say no, anything else (a key with a
// modifier, which belongs to the browser or a shortcut, or one typed in a text field) says nothing.
import { expect, it } from "vitest";
import { answerOf, isHeldEnter } from "../../../src/ui/confirm/confirmKey";

interface Extra {
  ctrlKey?: boolean;
  metaKey?: boolean;
  altKey?: boolean;
  target?: object;
}

const press = (key: string, extra: Extra = {}) =>
  answerOf({
    key,
    ctrlKey: false,
    metaKey: false,
    altKey: false,
    ...extra,
  } as Parameters<typeof answerOf>[0]);

it.each([
  ["y", {}, "yes"],
  ["n", {}, "no"],
  ["Escape", {}, "no"],
  ["a", {}, null],
  ["y", { ctrlKey: true, metaKey: true, altKey: true }, null],
  ["y", { target: { tagName: "INPUT" } }, null],
  ["n", { target: { isContentEditable: true } }, null],
])("key %s %j answers %s", (key, extra, answer) => {
  expect(press(key, extra)).toBe(answer);
});

// A held Enter on a button that opened a question answered Yes by key repeat.
it.each([
  ["Enter", true, true],
  ["Enter", false, false],
  ["y", true, false],
])("key %s repeating=%s is refused: %s", (key, repeat, refused) => {
  expect(isHeldEnter({ key, repeat })).toBe(refused);
});
