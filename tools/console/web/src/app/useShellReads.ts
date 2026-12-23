// The reads both shells need while signed in, mounted once beside whichever
// shell shows: the console's
// health checks (Settings and its pointer or tab words), the public
// edition's update status, and the window title with the counts
// (`(2 new, 1 needs you) Signal console`), so they show from another tab.
import { useEffect } from "react";
import { chatNewCount, useStore } from "../state";
import { APP_NAME, windowTitle } from "../status";
import { useConsoleHealth } from "./useConsoleHealth";
import { useUpdates } from "./useUpdates";

/** Keeps `document.title` on the counts; back to the plain name when the shell goes (signed out). */
function useWindowTitle(chatNew: number, needsYou: number): void {
  useEffect(() => {
    document.title = windowTitle(chatNew, needsYou);
    return () => {
      document.title = APP_NAME;
    };
  }, [chatNew, needsYou]);
}

/** Runs the shared reads; call it from a component mounted only while signed in. */
export function useShellReads(): void {
  const { state } = useStore();
  const isSettingsOpen = state.view === "system" || state.view === "setup";
  useConsoleHealth(isSettingsOpen);
  useUpdates();
  useWindowTitle(chatNewCount(state), state.tasks?.needsYou ?? 0);
}
