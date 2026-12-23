// The Audio hub's device list and its save (ds6 spec 1). The list is a process with a slow
// import (`audiohub devices --json`), so it is read on open and on `refresh()` and at no
// other time: no timer. Saving goes through the frame's settings route (`setup config`), so
// the file and `--list` stay the one record; after a clean save the list is read again so the
// `now:` lines follow. A 401 signs the page out, as the frame's reads do.
import { useCallback, useEffect, useRef, useState } from "react";
import { getToolJson, partError, saveToolSettings, UnauthorizedError } from "../../../../api";
import type { PagePart, SettingsSaveResult } from "../../../../api";
import { useStore } from "../../../../state";
import { parseDevicesRead } from "./parseDevices";
import type { DevicesReport } from "./parseDevices";

export const DEVICES_PATH = "/api/tools/audiohub/devices";
const TOOL = "audiohub";

export interface Devices {
  /** The last read; null before the first one ends. A failed read keeps nothing stale. */
  part: PagePart<DevicesReport> | null;
  /** Epoch ms the last read ended; null before it. */
  readAt: number | null;
  isReading: boolean;
  refresh: () => void;
  /** Saves `values` (setting id to device text); resolves with setup's reply, throws with its words. */
  save: (values: Readonly<Record<string, string>>) => Promise<SettingsSaveResult>;
}

/** Reads the device list on mount and on `refresh()`. */
export function useDevices(): Devices {
  const { dispatch } = useStore();
  const [part, setPart] = useState<PagePart<DevicesReport> | null>(null);
  const [readAt, setReadAt] = useState<number | null>(null);
  const [isReading, setIsReading] = useState(true); // the first read starts on mount
  // Only the newest read lands, so a slow earlier one can't overwrite a fresher list.
  const latest = useRef(0);

  const read = useCallback(() => {
    const mine = (latest.current += 1);
    const done = (next: PagePart<DevicesReport>) => {
      if (mine !== latest.current) return;
      setPart(next);
      setReadAt(Date.now());
      setIsReading(false);
    };
    getToolJson(DEVICES_PATH).then(
      (raw) => done(parseDevicesRead(raw)),
      (failure: unknown) => {
        if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        done({
          ok: false,
          error: partError(failure instanceof Error ? failure.message : String(failure)),
        });
      },
    );
  }, [dispatch]);

  const refresh = useCallback(() => {
    setIsReading(true);
    read();
  }, [read]);

  useEffect(() => {
    read();
  }, [read]);

  const save = useCallback(
    async (values: Readonly<Record<string, string>>) => {
      try {
        const result = await saveToolSettings(TOOL, values);
        if (Object.keys(result.errors).length === 0) refresh();
        return result;
      } catch (failure) {
        if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        throw failure;
      }
    },
    [refresh, dispatch],
  );

  return { part, readAt, isReading, refresh, save };
}
