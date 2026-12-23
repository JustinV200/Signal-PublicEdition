// A question that cuts work off takes no Yes in the first moment, so a double click can't
// answer it.
import { describe, expect, it } from "vitest";
import { isArmed } from "../../../src/ui/confirm/confirmKey";

describe("armed confirm", () => {
  it("Yes ignores a press before it's armed", () => {
    expect(isArmed(1000, 1000, 500)).toBe(false);
    expect(isArmed(1000, 1499, 500)).toBe(false);
    expect(isArmed(1000, 1500, 500)).toBe(true);
    // Every other question is armed at once.
    expect(isArmed(1000, 1000, 0)).toBe(true);
  });
});
