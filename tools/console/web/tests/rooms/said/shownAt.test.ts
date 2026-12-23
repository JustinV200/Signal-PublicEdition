// The time a message shows: the daemon's placed time when it gave one, else the sender's.
import { describe, expect, it } from "vitest";
import { shownAt } from "../../../src/rooms/said/shownAt";

describe("shownAt", () => {
  it.each([
    ["2026-12-21T09:00:00.000Z", "2026-12-21T09:00:00.000Z"],
    [null, "2031-01-01T00:00:00.000Z"],
  ])("with placedAt %s shows %s", (placedAt, expected) => {
    expect(shownAt({ at: "2031-01-01T00:00:00.000Z", placedAt })).toBe(expected);
  });
});
