// Key routing: a typed key reaches the composer from any focused control
// but a text field.
import { describe, expect, it } from "vitest";
import { sendsToInput } from "../../src/keys";

const PLAIN = { ctrlKey: false, metaKey: false, altKey: false };

describe("sendsToInput", () => {
  it.each([
    [{ key: "a" }, "BODY", undefined, true],
    [{ key: "a" }, "BUTTON", undefined, true],
    [{ key: "a" }, "INPUT", "checkbox", true],
    [{ key: "a" }, "INPUT", "text", false],
    [{ key: "a" }, "INPUT", undefined, false],
    [{ key: "a" }, "TEXTAREA", undefined, false],
    [{ key: "a" }, "SELECT", undefined, false],
    [{ key: " " }, "BUTTON", undefined, false],
    [{ key: "Enter" }, "BUTTON", undefined, false],
    [{ key: "a", ctrlKey: true }, "BODY", undefined, false],
  ])("%j with %s (%s) focused: %s", (key, tag, inputType, expected) => {
    expect(sendsToInput({ ...PLAIN, ...key }, tag, inputType)).toBe(expected);
  });
});
