// The new shell's tour as data (ds1 2, ds3 frame 3.9): three stops in tab-row
// order, Home, the first tool tab (skipped when no tool tab shows) and
// Settings. Pure, so where the tour is and what each stop opens are tested
// without a page. It uses the store's existing `tour`, `openTool` and `view`
// actions only: a stop's key travels in the store's `tourStop` as the View the
// `tour` action opens (`home`, `tool`, `system`).
import type { StoreAction, View } from "../../state";
import { shellPage } from "../tabs/tabSpecs";
import type { ShellTab } from "../tabs/tabSpecs";

export type TourStopKey = "home" | "tool" | "settings";

export interface TourStop {
  key: TourStopKey;
  /** The tab's name: Home, the tool page's name, Settings. */
  name: string;
  /** What the stop says after `The <name> tab, marked tour above: `. */
  text: string;
  /** The tool stop's tool id. */
  tool?: string;
}

const HOME_TEXT =
  'the chat with Main and its managers, with the agent tree beside it. Click an agent to talk to it. Anything waiting on you (a request for your OK, a question) is pinned above the chat, and this tab counts it: "1 needs you".';
const TOOL_TEXT =
  "a tool's page: its own view, its status and settings, and what it did lately. The box at the bottom asks Main about it. Each tool that is set up, Active and has Show tab on gets a tab like this.";
const SETTINGS_TEXT =
  "every tool's switches. Active runs a tool so agents can call it; Show tab puts its page in the tab row. A tool that reads \"not added to Claude Code yet\" is set up, but Claude can't use it until you press Add to Claude Code. Below: Skills, the look, models, full auto and Advanced.";

/** Home, the first tool tab (when there is one), Settings. */
export function shellTourStops(tabs: readonly ShellTab[]): TourStop[] {
  const toolTab = tabs.find((tab) => tab.target.kind === "tool");
  const tool: TourStop[] =
    toolTab && toolTab.target.kind === "tool"
      ? [{ key: "tool", name: toolTab.name, text: TOOL_TEXT, tool: toolTab.target.tool }]
      : [];
  return [
    { key: "home", name: "Home", text: HOME_TEXT },
    ...tool,
    { key: "settings", name: "Settings", text: SETTINGS_TEXT },
  ];
}

/** True when the open page is `stop`'s page (another tool's page is off the tour). */
function isStopOpen(stop: TourStop, open: { view: View; toolPage: string | null }): boolean {
  const page = shellPage(open.view);
  if (stop.key === "tool") return page === "tool" && open.toolPage === stop.tool;
  return page === stop.key;
}

/**
 * Where the tour is. The open page's stop when the open page is one (`isOnStop`); otherwise the
 * stop the store kept (`kept`, a View: `system`/`setup` is Settings, `tool` the tool stop, any
 * other view Home, as the new shell shows it), or the first stop when that isn't one now.
 */
export function tourPosition(
  stops: readonly TourStop[],
  open: { view: View; toolPage: string | null },
  kept: View,
): { at: number; isOnStop: boolean } {
  const onIndex = stops.findIndex((stop) => isStopOpen(stop, open));
  if (onIndex >= 0) return { at: onIndex, isOnStop: true };
  const page = shellPage(kept);
  const keptKey: TourStopKey = page === "tool" ? "tool" : page;
  return {
    at: Math.max(
      0,
      stops.findIndex((stop) => stop.key === keptKey),
    ),
    isOnStop: false,
  };
}

/** The ShellTab key a stop's tab has (`home`, `settings`, `tool:<id>`), for the `◂ tour` mark. */
export function stopTabKey(stop: TourStop): string {
  return stop.key === "tool" ? `tool:${stop.tool}` : stop.key;
}

/** The store actions that open `stop`: Home `tour home`; Settings `tour system`; a tool `openTool` then `tour tool`. */
export function stopActions(stop: TourStop): StoreAction[] {
  if (stop.key === "home") return [{ type: "tour", stop: "home" }];
  if (stop.key === "settings") return [{ type: "tour", stop: "system" }];
  return [
    { type: "openTool", tool: stop.tool ?? "" },
    { type: "tour", stop: "tool" },
  ];
}

/** The index of `saved` (a stop key) in `stops`, else 0. */
export function resumeIndex(stops: readonly TourStop[], saved: string | null): number {
  return Math.max(
    0,
    stops.findIndex((stop) => stop.key === saved),
  );
}
