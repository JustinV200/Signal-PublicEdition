// Whether the window is phone width (ds1 3.5's 720px), for words CSS can't change (a
// placeholder). Shared by the composer and the tool pages.
import { useMediaQuery } from "./useMediaQuery";

const NARROW_QUERY = "(max-width: 720px)";

/** True under 720px; false where there is no window (tests, server render). */
export function useIsNarrow(): boolean {
  return useMediaQuery(NARROW_QUERY);
}
