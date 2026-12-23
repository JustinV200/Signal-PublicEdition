// Where a layout slider sits for a saved text, and when it cannot be placed.
import { describe, expect, it } from "vitest";
import { sliderPosition } from "../../../src/toolpages/frame/side/layout/SliderControl";

const SPEC = { kind: "slider", min: 5, max: 120, step: 5, format: String } as const;

describe("sliderPosition", () => {
  it.each([
    ["30", { value: 30, position: 30, isOutside: false }],
    ["600", { value: 600, position: 120, isOutside: true }],
    ["1", { value: 1, position: 5, isOutside: true }],
    ["", null],
    ["abc", null],
  ])("%j", (draft, expected) => {
    expect(sliderPosition(draft, SPEC)).toEqual(expected);
  });
});
