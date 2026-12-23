// The new shell's tab row (plan D5): only tools that are set up, Active, Show
// tab on and have a page get a tab, between Home and Settings in row order;
// a tool tab is named by its page; Ctrl+1 is Home, Ctrl+2 to Ctrl+8 the tool
// tabs, Ctrl+9 Settings.
import { describe, expect, it } from "vitest";
import type { ToolSwitchRow } from "../../../src/api";
import { shellPage, shellTabs, tabForDigit, tabTools } from "../../../src/shell/tabs/tabSpecs";

function row(id: string, partial: Partial<ToolSwitchRow> = {}): ToolSwitchRow {
  const base = { setUp: true, active: true, showTab: true, needs: [], dependents: [] };
  return { id, name: id.toUpperCase(), switches: ["active", "showTab"], ...base, ...partial };
}

// A page names its tab; "nopage" has none.
const withPage = (tool: string) => (tool === "nopage" ? null : `${tool} page`);

describe("tab filter", () => {
  it.each([
    ["set up, Active, Show tab, has a page", row("mail"), true],
    ["not set up", row("mail", { setUp: false }), false],
    ["Active off", row("mail", { active: false }), false],
    ["Show tab off", row("mail", { showTab: false }), false],
    ["no page", row("nopage"), false],
  ] as const)("%s -> tab %s", (_, tool, hasTab) => {
    expect(tabTools([tool], withPage).length === 1).toBe(hasTab);
  });

  it("is exactly Home, the qualifying tools in row order, then Settings", () => {
    const tabs = shellTabs([row("mail"), row("vault", { showTab: false }), row("usage")], withPage);
    expect(tabs.map((tab) => tab.name)).toEqual(["Home", "mail page", "usage page", "Settings"]);
    expect(tabs.map((tab) => tab.shortcut)).toEqual(["Ctrl+1", "Ctrl+2", "Ctrl+3", "Ctrl+9"]);
  });
});

describe("tooltip", () => {
  it.each([
    ["a described tool", "Reads and sends mail", "Ctrl+2 · Reads and sends mail"],
    ["an undescribed tool", "", "Ctrl+2"],
  ])("%s", (_, description, shortcut) => {
    expect(shellTabs([row("mail", { description })], withPage)[1].shortcut).toBe(shortcut);
  });
});

describe("Ctrl+digit and pages", () => {
  // Eight tool tabs: the eighth has no key.
  const tabs = shellTabs(
    Array.from({ length: 8 }, (_, index) => row(`t${index}`)),
    withPage,
  );

  it.each([
    ["1", "Home"],
    ["2", "t0 page"],
    ["8", "t6 page"],
    ["9", "Settings"],
    ["0", undefined],
    ["k", undefined],
  ])("Ctrl+%s opens %s", (key, name) => {
    expect(tabForDigit(tabs, key)?.name).toBe(name);
  });

  it("gives a ninth tab no key, and maps views to pages", () => {
    expect(tabs[8].shortcut).toMatch(/^no key/);
    expect(["home", "tool", "system", "setup"].map((v) => shellPage(v as never))).toEqual([
      "home",
      "tool",
      "settings",
      "settings",
    ]);
  });
});
