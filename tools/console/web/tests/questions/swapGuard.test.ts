// What is ignored, and for how long, as the open dialog comes, changes and goes.
import { describe, expect, it } from "vitest";
import { makeSheetGuard } from "../../src/questions/swapGuard";

describe("sheet guard", () => {
  it.each([
    ["opening with nothing before", [null, "a"], false, false],
    ["the sheet goes", ["a", null], true, false],
    ["another takes its place", ["a", "b"], true, true],
    ["opening again after it went", ["a", null, "b"], true, false],
    ["the same one stays", ["a", "a"], false, false],
  ])("%s", (_why, ids, isCovered, isSwappedIn) => {
    let now = 5_000;
    const guard = makeSheetGuard(() => now);
    ids.forEach((id) => guard.onSheet(id));
    now += 999;
    expect([guard.isCovered(), guard.isSwappedIn()]).toEqual([isCovered, isSwappedIn]);
    now += 1;
    expect([guard.isCovered(), guard.isSwappedIn()]).toEqual([false, false]);
  });
});
