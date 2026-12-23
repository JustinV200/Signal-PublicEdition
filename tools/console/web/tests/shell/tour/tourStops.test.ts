// The new shell's tour stops: Home, the first tool tab (when one shows), Settings; where the
// tour is for each open page; and the store actions that open a stop.
import { describe, expect, it } from "vitest";
import type { ToolSwitchRow } from "../../../src/api";
import { shellTabs } from "../../../src/shell/tabs/tabSpecs";
import {
  resumeIndex,
  shellTourStops,
  stopActions,
  tourPosition,
} from "../../../src/shell/tour/tourStops";
import type { View } from "../../../src/state";

function row(id: string): ToolSwitchRow {
  return {
    id,
    name: id,
    setUp: true,
    active: true,
    showTab: true,
    needs: [],
    dependents: [],
    switches: ["active", "showTab"],
  };
}
const tabs = (...ids: string[]) => shellTabs(ids.map(row), (tool) => `${tool} page`);
const withTools = shellTourStops(tabs("mail", "usage"));
const noTools = shellTourStops(tabs());

describe("shellTourStops", () => {
  it.each([
    ["with tool tabs", withTools, ["home", "tool", "settings"], "mail page"],
    ["without a tool tab", noTools, ["home", "settings"], undefined],
  ])("%s", (_, stops, keys, toolName) => {
    expect(stops.map((stop) => stop.key)).toEqual(keys);
    expect(stops.find((stop) => stop.key === "tool")?.name).toBe(toolName);
  });
});

describe("tourPosition", () => {
  const open = (view: View, toolPage: string | null = null) => ({ view, toolPage });
  it.each([
    ["Home open", withTools, open("home"), "home", { at: 0, isOnStop: true }],
    ["Settings open", withTools, open("system"), "home", { at: 2, isOnStop: true }],
    ["first tool open", withTools, open("tool", "mail"), "tool", { at: 1, isOnStop: true }],
    ["another tool open", withTools, open("tool", "usage"), "tool", { at: 1, isOnStop: false }],
    [
      "off the tour, kept Settings",
      withTools,
      open("tool", "usage"),
      "system",
      { at: 2, isOnStop: false },
    ],
    ["no tool stop, kept tool", noTools, open("tool", "usage"), "tool", { at: 0, isOnStop: false }],
  ])("%s", (_, stops, openPage, kept, expected) => {
    expect(tourPosition(stops, openPage, kept as View)).toEqual(expected);
  });
});

describe("stopActions and resumeIndex", () => {
  it("opens each stop through the store's own actions, and resumes by key", () => {
    expect(stopActions(withTools[1])).toEqual([
      { type: "openTool", tool: "mail" },
      { type: "tour", stop: "tool" },
    ]);
    expect(stopActions(withTools[2])).toEqual([{ type: "tour", stop: "system" }]);
    expect(resumeIndex(withTools, "settings")).toBe(2);
    expect(resumeIndex(withTools, "junk")).toBe(0);
  });
});
