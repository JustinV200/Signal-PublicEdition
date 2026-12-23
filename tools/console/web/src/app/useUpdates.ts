// Reads the public edition's update status (GET /api/updates) into the store:
// at sign-in, every few minutes (the server does the real 6-hour checks; this
// only picks up its answer), on Refresh, and whenever a check, update or undo
// bumps `updatesTick`. While the server says an update is running, and after
// such a bump while reads fail (an apply ends by restarting the console), it
// reads every few seconds until one works. A 404 is a copy without the update route: the
// store holds null, which hides every update surface, and reading stops. A
// failed read keeps the last status; a 401 signs the page out.
import { useEffect, useState } from "react";
import { getUpdates, UnauthorizedError } from "../api";
import { useStore } from "../state";

const POLL_MS = 5 * 60 * 1000;
const FAST_MS = 3000;
// About two minutes of fast retries for a restart to finish.
const MAX_FAST_FAILURES = 40;

/** Keeps `state.updates` filled. Mounted once, by the shell. */
export function useUpdates(): void {
  const { state, dispatch } = useStore();
  const { updatesTick, refreshTick } = state;
  const [isPrivate, setIsPrivate] = useState(false);

  useEffect(() => {
    if (isPrivate) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let failures = 0;
    const expectsRestart = updatesTick > 0;
    const next = (ms: number) => {
      timer = setTimeout(() => void read(), ms);
    };
    const read = async () => {
      try {
        const updates = await getUpdates();
        if (cancelled) return;
        // A reply that says the edition lacks it is as good as a 404.
        const shown = updates?.availableInEdition ? updates : null;
        dispatch({ type: "updates", updates: shown });
        if (shown === null) return setIsPrivate(true);
        failures = 0;
        next(shown.running ? FAST_MS : POLL_MS);
      } catch (failure) {
        if (cancelled) return;
        if (failure instanceof UnauthorizedError) return dispatch({ type: "auth", auth: "out" });
        // Any other failure keeps the last status and tries again.
        failures += 1;
        next(expectsRestart && failures <= MAX_FAST_FAILURES ? FAST_MS : POLL_MS);
      }
    };
    void read();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [updatesTick, refreshTick, isPrivate, dispatch]);
}
