// The Needs you feed: mounted once (the shell), it reads GET /api/needs-you on mount, every
// 15 s while the page is visible, when it becomes visible again and on the Refresh tick. A
// failed read keeps the last data and stores its words; a 401 signs the page out.
import { useCallback, useEffect, useSyncExternalStore } from "react";
import { getNeedsYou, UnauthorizedError } from "../../api";
import { useStore } from "../../state";
import { usePageVisible } from "../../ui";
import { getSnapshot, loadNow, setData, setError, setLoader, subscribe } from "./feedStore";
import type { FeedSnapshot } from "./feedStore";

/** How often the list is read while Home is in view. */
const POLL_MS = 15_000;

/** Mount once: keeps the store fresh. */
export function useNeedsYouFeed(): void {
  const { state, dispatch } = useStore();
  const { refreshTick } = state;
  const isVisible = usePageVisible();
  const read = useCallback(() => {
    getNeedsYou()
      .then(setData)
      .catch((failure: unknown) => {
        if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        else setError(failure instanceof Error ? failure.message : String(failure));
      });
  }, [dispatch]);

  useEffect(() => {
    setLoader(read);
    return () => setLoader(null);
  }, [read]);

  // Reads on mount, on a Refresh and when the page comes back; polls only while visible.
  useEffect(() => {
    if (!isVisible) return;
    read();
    const timer = setInterval(read, POLL_MS);
    return () => clearInterval(timer);
  }, [read, isVisible, refreshTick]);
}

/** The list as last read. */
export function useNeedsYou(): FeedSnapshot {
  return useSyncExternalStore(subscribe, getSnapshot);
}

/** Reads the list now (after an answer, Done, Snooze or Undo). */
export function refreshNeedsYou(): void {
  loadNow();
}
