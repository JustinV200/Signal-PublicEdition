// Whether a CSS media query matches, kept live as the window changes, for what CSS can't
// change by itself (a placeholder, which pane shows).
import { useCallback, useSyncExternalStore } from "react";

/** True while `query` matches; false where there is no window (tests, server render). */
export function useMediaQuery(query: string): boolean {
  const subscribe = useCallback(
    (onChange: () => void) => {
      const media = window.matchMedia(query);
      media.addEventListener("change", onChange);
      return () => media.removeEventListener("change", onChange);
    },
    [query],
  );
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(query).matches,
    () => false,
  );
}
