// The tab row's saved rows: a cold open draws the tool tabs before any server read.
import { describe, expect, it } from "vitest";
import { loadToolSwitchRows } from "../../src/state/prefs";
import { startState } from "../../src/state";
import { shellTabs } from "../../src/shell/tabs/tabSpecs";

const ROW = {
  id: "mail",
  name: "Mail",
  setUp: true,
  active: true,
  showTab: true,
  needs: [],
  dependents: [],
  switches: ["active", "showTab"],
};

describe("saved tool switch rows", () => {
  it("tabs render from saved rows before the first read", () => {
    const loaded = loadToolSwitchRows({ getItem: () => JSON.stringify([ROW]) });
    const state = startState({ view: null, tool: null, agent: null }, loaded);
    const keys = shellTabs(state.toolSwitches ?? [], () => "Mail").map((tab) => tab.key);
    expect(keys).toContain("tool:mail");
  });

  it("a bad or empty saved value gives null, so the tab row waits for the read", () => {
    expect(loadToolSwitchRows({ getItem: () => "{not json" })).toBeNull();
    expect(loadToolSwitchRows({ getItem: () => "[]" })).toBeNull();
    expect(loadToolSwitchRows(null)).toBeNull();
  });
});
