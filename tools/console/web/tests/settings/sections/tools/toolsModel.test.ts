// Settings > Tools' pure rules: which tabs are hidden, and the words for each state of the read.
import { describe, expect, it } from "vitest";
import type { ToolHealth, ToolSwitchRow } from "../../../../src/api";
import { hiddenTabTools, toolsListWords } from "../../../../src/settings/sections/tools/toolsModel";

function switchRow(over: Partial<ToolSwitchRow>): ToolSwitchRow {
  return {
    id: "mail",
    name: "Mail",
    setUp: true,
    active: true,
    showTab: true,
    needs: [],
    dependents: [],
    switches: ["active", "showTab"],
    ...over,
  };
}

describe("hiddenTabTools", () => {
  it.each<[string, Partial<ToolSwitchRow>, boolean, string[]]>([
    ["a shown tab", {}, true, []],
    ["Show tab off", { showTab: false }, true, ["mail"]],
    ["Active off", { active: false }, true, ["mail"]],
    ["no page", { showTab: false }, false, []],
    ["not set up", { setUp: false, showTab: false }, true, []],
  ])("%s", (_name, over, hasPage, listed) => {
    expect(hiddenTabTools([switchRow(over)], () => hasPage)).toEqual(listed);
  });
});

describe("toolsListWords", () => {
  const rows = [{ state: "active", active: true, wired: true } as ToolHealth];
  it.each<[string, ToolHealth[] | null, boolean, string | null, string, string | null]>([
    ["first read", null, true, null, "checking…", "Reading setup status…"],
    [
      "first read failed",
      null,
      false,
      "boom",
      "Not updating: boom",
      "Can't read setup status: boom",
    ],
    ["re-reading", rows, true, null, "checking…", null],
    ["re-read failed", rows, false, "boom", "Not updating: boom", null],
    ["read", rows, false, null, "1 active · 0 down · 0 not set up", null],
  ])("%s", (_name, given, loading, error, meta, bodyLine) => {
    expect(toolsListWords({ rows: given, loading, error })).toEqual({ meta, bodyLine });
  });
});
