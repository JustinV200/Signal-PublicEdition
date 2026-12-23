// Whether the window is phone width (ds1 3.5's 720px), kept live as it
// resizes, for words CSS can't change (the composer's placeholder).
import { useSyncExternalStore } from "react";

const NARROW_QUERY = "(max-width: 720px)";

function subscribe(onChange: () => void): () => void {
  const query = window.matchMedia(NARROW_QUERY);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

/** True under 720px; false where there is no window (tests, server render). */
export function useIsNarrow(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(NARROW_QUERY).matches,
    () => false,
  );
}
