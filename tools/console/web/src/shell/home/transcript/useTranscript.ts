// Reads one subagent's transcript for Home: the newest page when it mounts, then (while the
// subagent runs) the pages after the last one every 2 s, plus `Show earlier` going back.
// The caller mounts it with a `key` of the manager and subagent, so a different subagent starts
// from scratch. A failed read keeps what is shown and is retried on the next round (or by Try
// again once the subagent has stopped); a 401 signs the page out, as every request does.
import { useCallback, useEffect, useRef, useState } from "react";
import { getTranscript, UnauthorizedError } from "../../../api";
import { useStore } from "../../../state";
import { usePageVisible } from "../../../ui";
import { startPoller } from "./poller";
import { appendPage, fromFirstPage, LOADING_VIEW, prependPage } from "./transcriptState";
import type { TranscriptView } from "./transcriptState";

/** Time between reads while the subagent runs. */
export const POLL_MS = 2000;
/** Newer pages read in one round when the log grew by more than one page. */
const MAX_PAGES_PER_ROUND = 10;

export interface TranscriptHandle {
  view: TranscriptView;
  /** Reads the page before the first one shown; no-op while one is on its way. */
  showEarlier: () => void;
  isEarlierPending: boolean;
  /** Reads again now (Try again). */
  retry: () => void;
}

/**
 * @param agentId The manager the subagent runs under.
 * @param subId The subagent's id (the tree's).
 * @param isRunning Whether the tree says it runs; polling follows it, with one last read after.
 */
export function useTranscript(
  agentId: string,
  subId: string,
  isRunning: boolean,
): TranscriptHandle {
  const { dispatch } = useStore();
  const isVisible = usePageVisible();
  const [view, setView] = useState<TranscriptView>(LOADING_VIEW);
  const [isEarlierPending, setEarlierPending] = useState(false);
  const viewRef = useRef(view);
  const runningRef = useRef(isRunning);
  const aliveRef = useRef(false);
  const isReadingRef = useRef(false);

  const apply = useCallback((next: TranscriptView) => {
    if (!aliveRef.current) return;
    viewRef.current = next;
    setView(next);
  }, []);

  /** Shows a failed read in words; the view's entries stay. */
  const fail = useCallback(
    (failure: unknown) => {
      if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      const reason = failure instanceof Error ? failure.message : String(failure);
      apply({ ...viewRef.current, error: reason });
    },
    [apply, dispatch],
  );

  /** The opening read, or the pages after the last one shown. */
  const readNewer = useCallback(async () => {
    if (isReadingRef.current) return; // One read at a time: the opening one can outlast a round.
    isReadingRef.current = true;
    try {
      if (viewRef.current.phase !== "ready") {
        apply(fromFirstPage(await getTranscript(agentId, subId)));
        return;
      }
      for (let round = 0; round < MAX_PAGES_PER_ROUND; round++) {
        const before = viewRef.current.end;
        const page = await getTranscript(agentId, subId, { after: before });
        apply(appendPage(viewRef.current, page));
        if (!page.found || page.end >= page.size || page.end <= before) return;
      }
    } catch (failure) {
      fail(failure);
    } finally {
      isReadingRef.current = false;
    }
  }, [agentId, subId, apply, fail]);

  useEffect(() => {
    runningRef.current = isRunning;
  }, [isRunning]);

  useEffect(() => {
    aliveRef.current = true;
    return () => {
      aliveRef.current = false;
    };
  }, []);

  // Reads and polls only while the page is visible; coming back reads once and polls again.
  useEffect(() => {
    if (!isVisible) return;
    void readNewer();
    const poller = startPoller(readNewer, () => runningRef.current, POLL_MS);
    return () => poller.stop();
  }, [readNewer, isVisible]);

  const showEarlier = useCallback(() => {
    if (isEarlierPending || !viewRef.current.hasEarlier) return;
    setEarlierPending(true);
    getTranscript(agentId, subId, { before: viewRef.current.start })
      .then((page) => apply(prependPage(viewRef.current, page)))
      .catch(fail)
      .finally(() => setEarlierPending(false));
  }, [agentId, subId, isEarlierPending, apply, fail]);

  return { view, showEarlier, isEarlierPending, retry: () => void readNewer() };
}
