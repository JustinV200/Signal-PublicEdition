// The console's first state: opened on the view or agent the URL asked for, with the tab row
// seeded from the tool switch rows saved by the last visit (state/prefs/toolSwitchRows).
import type { ToolSwitchRow } from "../api";
import { loadToolSwitchRows } from "./prefs";
import type { HashLink } from "./session";
import { HOME_VIEW, initialState, VIEWS } from "./reducer";
import type { AppState } from "./types";

/**
 * The first state, opened on `view` (when it names a view) the wizard at `tool` and Home at
 * `agent`'s chat (main's, once a tree without that agent arrives). The tab row starts from
 * `savedRows` (the last read, from localStorage) until the first read answers.
 */
export function startState(
  { view, tool, agent }: Pick<HashLink, "view" | "tool" | "agent">,
  savedRows: readonly ToolSwitchRow[] | null = loadToolSwitchRows(),
): AppState {
  const known = VIEWS.find((name) => name === view);
  const setupTool = known === "setup" ? tool : null;
  // The tool's page is kept as the wizard's place, as an `openSetup` jump keeps it.
  const setupPage = setupTool === null ? null : `tool:${setupTool}`;
  return {
    ...initialState,
    view: known ?? HOME_VIEW,
    setupTool,
    setupPage,
    toolSwitches: savedRows,
    agents: { ...initialState.agents, target: agent },
  };
}
