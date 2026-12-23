// Reads the run settings (GET /api/tools/jobhunt/run-settings) on mount and again whenever a
// write finishes (`reload`). A read that fails is held as words for the page's Check again.
import { useCallback, useEffect, useRef, useState } from "react";
import { getToolJson } from "../../../../api";
import { parseRunSettings } from "./parseRunSettings";
import type { RunSettingsRead } from "./parseRunSettings";

export const RUN_SETTINGS_PATH = "/api/tools/jobhunt/run-settings";
const UNREADABLE = "the job runner's settings came back in a shape this page can't read";

export interface RunSettingsState {
  /** The last good read; null before the first one lands. */
  read: RunSettingsRead | null;
  /** Words for a failed read; null when the last read worked. */
  error: string | null;
  reload: () => void;
}

/** The settings, and `reload` to read them again. */
export function useRunSettings(): RunSettingsState {
  const [read, setRead] = useState<RunSettingsRead | null>(null);
  const [error, setError] = useState<string | null>(null);
  const isLive = useRef(true);
  const ticket = useRef(0);

  const reload = useCallback(() => {
    const mine = ++ticket.current;
    getToolJson(RUN_SETTINGS_PATH).then(
      (data) => {
        // A read overtaken by a newer one, or one after unmount, is dropped.
        if (!isLive.current || mine !== ticket.current) return;
        const parsed = parseRunSettings(data);
        setError(parsed ? null : UNREADABLE);
        if (!parsed) return;
        setRead(parsed);
      },
      (failure: unknown) => {
        if (!isLive.current || mine !== ticket.current) return;
        setError(failure instanceof Error ? failure.message : String(failure));
      },
    );
  }, []);

  useEffect(() => {
    isLive.current = true;
    reload();
    return () => {
      isLive.current = false;
    };
  }, [reload]);

  return { read, error, reload };
}
