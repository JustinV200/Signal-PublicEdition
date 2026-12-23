// The tour's stops for the tabs showing now (Home, the first tool tab,
// Settings), re-derived when the switch rows change; shared by Help's start
// button, the tour bar and the tab row's `◂ tour` mark.
import { useMemo } from "react";
import { useStore } from "../../state";
import { pageNameOf } from "../tabs/ShellTabs";
import { shellTabs } from "../tabs/tabSpecs";
import { shellTourStops } from "./tourStops";
import type { TourStop } from "./tourStops";

/** The current stops, in row order. */
export function useShellTourStops(): TourStop[] {
  const { state } = useStore();
  return useMemo(
    () => shellTourStops(shellTabs(state.toolSwitches ?? [], pageNameOf)),
    [state.toolSwitches],
  );
}
