// Keeps the open tool page's data read: every part on open and on the Refresh tick,
// then the page's poll parts every 10 s while the window is visible: the view and the
// activity for a poll page, only the activity for an events page (its view is read on
// open, Refresh and after a save). The status is not re-read that often: it runs every
// tool's check, so it is read on open, after a save and on Check again. A `schedules` event
// for this tool (or any, on the Scheduler page) re-reads the view, activity and settings. A failed read
// keeps the last data and records why; a 401 signs the page out.
import { useCallback, useEffect, useRef, useState } from "react";
import { checkTool, getToolPage, UnauthorizedError } from "../../../api";
import type { PagePartName } from "../../../api";
import { useStore } from "../../../state";
import { usePageVisible } from "../../../ui";
import { failedRead } from "./mergeRead";
import type { ToolPageSnapshot } from "./mergeRead";
import { applyRead, useToolPageSnapshot } from "./pageStore";

/** How often the open page re-reads its view and activity. */
export const PAGE_POLL_MS = 10_000;
const ALL_PARTS: readonly PagePartName[] = ["status", "settings", "activity", "view", "advanced"];
// What a schedule change re-reads. `settings` is in because a run time can live there (mail-digest's
// `RunTimes`).
const SCHEDULE_PARTS: readonly PagePartName[] = ["view", "activity", "settings"];

export interface PageReads {
  snapshot: ToolPageSnapshot;
  /** Reads `parts` now (all of them when left out); never skipped, so a save always sees its result. */
  reload: (parts?: readonly PagePartName[]) => Promise<void>;
  /** A fresh status read (the server cache skipped), then the view and activity. */
  checkAgain: () => Promise<void>;
  isChecking: boolean;
}

function wordsOf(failure: unknown): string {
  return failure instanceof Error ? failure.message : String(failure);
}

/** Reads and keeps `tool`'s page data while its page is open; `pollParts` are re-read each tick. */
export function usePageReads(tool: string, pollParts: readonly PagePartName[]): PageReads {
  const { state, dispatch } = useStore();
  const { refreshTick } = state;
  const isVisible = usePageVisible();
  const snapshot = useToolPageSnapshot(tool);
  const [isChecking, setIsChecking] = useState(false);
  // Whether a read is running, so the poll skips a tick rather than stack on it.
  const inFlight = useRef(false);

  const reload = useCallback(
    async (parts: readonly PagePartName[] = ALL_PARTS) => {
      inFlight.current = true;
      try {
        applyRead(tool, await getToolPage(tool, parts), Date.now());
      } catch (failure) {
        if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        else applyRead(tool, failedRead(parts, wordsOf(failure)), Date.now());
      } finally {
        inFlight.current = false;
      }
    },
    [tool, dispatch],
  );

  const checkAgain = useCallback(async () => {
    setIsChecking(true);
    try {
      applyRead(tool, { status: await checkTool(tool) }, Date.now());
    } catch (failure) {
      if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      else applyRead(tool, failedRead(["status"], wordsOf(failure)), Date.now());
    } finally {
      setIsChecking(false);
    }
    await reload(pollParts);
  }, [tool, dispatch, reload, pollParts]);

  useEffect(() => {
    void reload();
  }, [reload, refreshTick]);

  // A schedule changed in the console: this page re-reads at once when it is the Scheduler or
  // the changed tool's own page. Skips the seq already there on mount (an old change).
  const changed = state.schedulesChanged;
  const firstSeq = useRef(changed?.seq ?? 0);
  useEffect(() => {
    if (!changed || changed.seq === firstSeq.current) return;
    firstSeq.current = changed.seq;
    if (changed.tool === tool || tool === "scheduler") void reload(SCHEDULE_PARTS);
  }, [changed, tool, reload]);

  useEffect(() => {
    if (!isVisible) return;
    // A poll waits for the read still running, so a slow tool CLI never gets a second process.
    const timer = setInterval(() => {
      if (!inFlight.current) void reload(pollParts);
    }, PAGE_POLL_MS);
    return () => clearInterval(timer);
  }, [isVisible, reload, pollParts]);

  return { snapshot, reload, checkAgain, isChecking };
}
