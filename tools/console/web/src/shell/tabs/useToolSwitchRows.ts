// Keeps the store's tool switch rows (GET /api/tools/switches) read for the
// new shell's tab row and the header's `Usage off`: on mount, each time the
// page shown changes (so leaving Settings after a flip updates the row), and on
// the Refresh tick. A failed read keeps the last rows (the tabs don't blink
// away); a 401 signs the page out. The rows are saved to localStorage as they change, so the
// next cold open draws the tabs from them (state/prefs/toolSwitchRows).
import { useEffect } from "react";
import { getToolSwitches, UnauthorizedError } from "../../api";
import { saveToolSwitchRows, useStore } from "../../state";
import type { ShellPage } from "./tabSpecs";

/** Reads the rows whenever `page` (the page shown) changes, and saves them for the next cold open. */
export function useToolSwitchRows(page: ShellPage): void {
  const { state, dispatch } = useStore();
  const { refreshTick, toolSwitches } = state;
  // The one place the rows are saved (every dispatch of them lands here).
  useEffect(() => {
    if (toolSwitches) saveToolSwitchRows(toolSwitches);
  }, [toolSwitches]);
  useEffect(() => {
    let isCurrent = true;
    getToolSwitches()
      .then((rows) => {
        if (isCurrent) dispatch({ type: "toolSwitches", rows });
      })
      .catch((failure: unknown) => {
        if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        // The last rows stay; Settings > Tools shows the reason in words.
        else console.error("couldn't read the tool switches", failure);
      });
    return () => {
      isCurrent = false;
    };
  }, [page, refreshTick, dispatch]);
}
