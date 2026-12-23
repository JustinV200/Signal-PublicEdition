// The row cap: 8 rows, fewer in a short window, never under 3.
import { describe, expect, it } from "vitest";
import { popRows } from "../../../../src/shell/home/composer/items/popRows";

describe("popRows", () => {
  it.each([
    [400, 30, 20, false, 8],
    [150, 30, 20, false, 5],
    [40, 30, 20, false, 3],
    [400, 0, 20, false, 8],
    // The `+ N more` line takes a row's height when the list overflows.
    [240, 30, 20, true, 7],
    [240, 30, 6, true, 8],
  ])(
    "room %i, row %i, %i rows, more line %s: %i rows",
    (roomPx, rowPx, total, hasMoreLine, rows) => {
      expect(popRows({ roomPx, rowPx, total, hasMoreLine })).toBe(rows);
    },
  );
});
