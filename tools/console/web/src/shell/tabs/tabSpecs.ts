// The new shell's tab row as data (plan D5, ds1 3.3): Home, then every tool
// that is set up, Active, Show tab on and has a page, in registry order, then
// Settings; which page a view shows; and which tab Ctrl+digit opens (Ctrl+1
// Home, Ctrl+2 to Ctrl+8 the tool tabs in row order, Ctrl+9 Settings). Pure,
// so the filter and the keys are tested without a page.
import type { ToolSwitchRow } from "../../api";
import type { View } from "../../state";

/** What a tab opens. */
export type TabTarget = { kind: "home" } | { kind: "tool"; tool: string } | { kind: "settings" };

/** The page a view shows in the new shell: tool and Settings views, else Home. */
export type ShellPage = TabTarget["kind"];

export interface ShellTab {
  /** `home`, `settings` or `tool:<id>`: stable across renders. */
  key: string;
  name: string;
  target: TabTarget;
  /** The tooltip: the key (e.g. `Ctrl+2`, or why a ninth tool tab has none), then a tool's one-line description. */
  shortcut: string;
}

const HOME_DIGIT = "1";
const SETTINGS_DIGIT = "9";
// Ctrl+2 is the first tool tab, Ctrl+8 the seventh; Home and Settings hold 1 and 9.
const FIRST_TOOL_DIGIT = 2;
const LAST_TOOL_DIGIT = 8;
const DESCRIPTION_JOINER = " · ";
const NO_KEY = "no key: Ctrl+2 to Ctrl+8 open the first seven tool tabs";

const HOME_TAB: ShellTab = {
  key: "home",
  name: "Home",
  target: { kind: "home" },
  shortcut: `Ctrl+${HOME_DIGIT}`,
};
const SETTINGS_TAB: ShellTab = {
  key: "settings",
  name: "Settings",
  target: { kind: "settings" },
  shortcut: `Ctrl+${SETTINGS_DIGIT}`,
};

/** A tool's page name (the page module's `name`), or null when it has no page. */
export type PageName = (tool: string) => string | null;

/**
 * The tools that get a tab: set up, Active, Show tab on and with a page, in row order.
 *
 * @param rows GET /api/tools/switches' rows (registry order).
 * @param pageName The tool's page name; null when it has no page.
 */
export function tabTools(rows: readonly ToolSwitchRow[], pageName: PageName): ToolSwitchRow[] {
  return rows.filter((row) => row.setUp && row.active && row.showTab && pageName(row.id) !== null);
}

/** The whole row: Home, the tool tabs (named by their pages), Settings. */
export function shellTabs(rows: readonly ToolSwitchRow[], pageName: PageName): ShellTab[] {
  const tools = tabTools(rows, pageName).map((row, index): ShellTab => {
    const digit = FIRST_TOOL_DIGIT + index;
    const key = digit <= LAST_TOOL_DIGIT ? `Ctrl+${digit}` : NO_KEY;
    return {
      key: `tool:${row.id}`,
      name: pageName(row.id) ?? row.name,
      target: { kind: "tool", tool: row.id },
      shortcut: row.description ? `${key}${DESCRIPTION_JOINER}${row.description}` : key,
    };
  });
  return [HOME_TAB, ...tools, SETTINGS_TAB];
}

/** The tab Ctrl+`key` opens in `tabs`, or undefined for a key that opens none. */
export function tabForDigit(tabs: readonly ShellTab[], key: string): ShellTab | undefined {
  if (key === HOME_DIGIT) return tabs[0];
  if (key === SETTINGS_DIGIT) return tabs[tabs.length - 1];
  const digit = Number(key);
  if (!Number.isInteger(digit) || digit < FIRST_TOOL_DIGIT || digit > LAST_TOOL_DIGIT)
    return undefined;
  const tools = tabs.filter((tab) => tab.target.kind === "tool");
  return tools[digit - FIRST_TOOL_DIGIT];
}

/** Which page `view` shows: Settings for `system` and `setup`, a tool's for `tool`, else Home. */
export function shellPage(view: View): ShellPage {
  if (view === "system" || view === "setup") return "settings";
  return view === "tool" ? "tool" : "home";
}

/** The key of the open tab, given the view and the tool page last opened. */
export function openTabKey(view: View, toolPage: string | null): string {
  const page = shellPage(view);
  return page === "tool" ? `tool:${toolPage ?? ""}` : page;
}
