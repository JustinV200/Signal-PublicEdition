// What a save sends (the change, never the list) and what an unsaved edit keeps.
import { describe, expect, it } from "vitest";
import {
  draftView,
  NO_CHANGE,
  settled,
  shownList,
  toggled,
} from "../../../../../src/toolpages/comms/rooms/settings/form";
import type { Known } from "../../../../../src/toolpages/comms/rooms/settings/form";

const known = (value: string): Known<string> => ({ kind: "known", value });

describe("changeSet", () => {
  it("never undoes another window's change", () => {
    let change = toggled(NO_CHANGE, "Read", ["Read"]);
    change = toggled(change, "Shell", ["Read"]);
    // Meanwhile another window removed Read and added Grep.
    expect(shownList(["Grep"], change)).toEqual(["Grep", "Shell"]);
    expect(settled(change, ["Grep"])).toEqual({ add: ["Shell"], remove: [] });
    expect(toggled(change, "Shell", ["Grep"]).add).toEqual([]);
    // Shell was saved and the change still lists it: the first click must untick it.
    expect(shownList(["Shell"], toggled(change, "Shell", ["Shell"]))).toEqual([]);
  });
});

describe("draftView", () => {
  const held = { value: "mine", base: "old" };
  it.each<[string, Known<string>, string | undefined, boolean, boolean]>([
    ["the server unchanged", known("old"), "mine", true, false],
    ["someone else changed it", known("theirs"), "mine", true, true],
    ["your save arrived", known("mine"), "mine", false, false],
    ["a failed read keeps what you typed", { kind: "failed" }, "mine", true, false],
  ])("%s", (_name, current, value, isTouched, isStale) => {
    expect(draftView(held, current)).toMatchObject({ value, isTouched, isStale });
  });

  it("follows the server while untouched, and keeps a `was` to send", () => {
    expect(draftView(null, known("b"))).toMatchObject({ value: "b", base: "b" });
    expect(draftView(held, known("theirs")).base).toBe("old");
  });
});
