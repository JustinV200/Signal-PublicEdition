// The order a tree group keeps while the pointer is in it: shown order wins, new rows go last,
// removed rows go at once.
import { describe, expect, it } from "vitest";
import { steadyOrder } from "../../../src/ui/steady/steadyOrder";

describe("steadyOrder", () => {
  it.each([
    [
      "the daemon moved a row up: the shown order holds",
      ["a", "b", "c"],
      ["c", "a", "b"],
      ["a", "b", "c"],
    ],
    ["a new id joins at the end", ["a", "b"], ["n", "b", "a"], ["a", "b", "n"]],
    ["a removed id is dropped at once", ["a", "b", "c"], ["c", "a"], ["a", "c"]],
    ["nothing shown yet: the daemon's order", [], ["x", "y"], ["x", "y"]],
  ])("%s", (_name, shown, next, expected) => {
    expect(steadyOrder(shown, next)).toEqual(expected);
  });
});
