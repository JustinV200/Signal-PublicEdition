// What a join report row sends: only the edited part, and no path that isn't a plain local one.
import { describe, expect, it } from "vitest";
import {
  pathLines,
  rowPlan,
} from "../../../../../src/toolpages/comms/rooms/settings/share/reportWords";

const good = "C:\\notes\\a.txt";
const saved = {
  ticked: ["information" as const],
  information: "hi",
  files: [{ name: "a.txt", size: 1 }],
  scripts: [],
  collecting: false,
  tooBig: false,
};

describe("the typed file list", () => {
  it.each([
    ["\\\\host\\share\\x", "Line 1: network paths can't be used"],
    ["//host/x", "Line 1: network paths can't be used"],
    ["\\\\?\\C:\\x", "Line 1: network paths can't be used"],
    ["\\\\.\\pipe\\x", "Line 1: network paths can't be used"],
    ['"\\\\host\\x"', "Line 1: network paths can't be used"],
    ["x.txt", "Line 1: a full path is needed"],
    ["C:x", "Line 1: a full path is needed"],
    [`${good}\n\n${good}`, "Line 2: a full path is needed"],
    [Array(65).fill(good).join("\n"), "At most 64 files."],
    [[...Array(40).fill(good), "x", ...Array(23).fill(good)].join("\n"), "Line 41"],
  ])("refuses %j", (text, error) => {
    expect(pathLines(text)).toEqual({ error: expect.stringContaining(error) });
  });

  it("takes quoted paths and a trailing newline", () => {
    expect(pathLines(`"${good}"\r\nD:/b\n`)).toEqual({ paths: [good, "D:/b"] });
    expect(pathLines("/home/me/a.txt")).toEqual({ paths: ["/home/me/a.txt"] });
    expect(pathLines("\n")).toEqual({ paths: [] });
  });
});

describe("one row's Save", () => {
  it("sends nothing untouched, and only its own part when edited", () => {
    expect(rowPlan("information", saved, {}).change).toBeNull();
    expect(rowPlan("information", saved, { information: "new" }).change).toEqual({
      part: "information",
      on: true,
      information: "new",
    });
    expect(rowPlan("files", saved, { on: true }, good).change).toEqual({
      part: "files",
      on: true,
      files: [good],
    });
  });

  it("unticking sends no content, whatever was typed", () => {
    const plan = rowPlan("information", saved, { on: false, information: "new" });
    expect(plan.change).toEqual({ part: "information", on: false });
    expect(plan.isGiving).toBe(false);
  });

  it("holds a bad list or a nameless script back", () => {
    expect(rowPlan("files", saved, { on: true }, "x").change).toBeNull();
    const nameless = { on: true, scripts: [{ name: "", about: "does things" }] };
    expect(rowPlan("scripts", saved, nameless).error).toBe("Give every script a name.");
  });
});
