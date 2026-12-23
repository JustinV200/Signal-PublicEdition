// Where the new shell's tour was left: one stop key in localStorage, so Help's
// `Take the tour` resumes there and Finish forgets it.
import type { TourStopKey } from "./tourStops";

const STORAGE_KEY = "signal-console-shell-tour-stop";

/** The remembered stop key, or null when none is saved or storage is blocked. */
export function loadTourStop(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    // Storage blocked: the tour starts at its first stop.
    return null;
  }
}

/** Remembers `key` for the next start; null forgets it (the tour was finished). */
export function saveTourStop(key: TourStopKey | null): void {
  try {
    if (key) localStorage.setItem(STORAGE_KEY, key);
    else localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Storage blocked: the tour still runs, it just starts over next time.
  }
}
