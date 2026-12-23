// What is half typed or picked for a waiting request, kept outside the components so leaving a
// page loses nothing. In memory only. Each entry is tied to what the request said, so it never
// shows under another request, or under the same one once that has changed.
import { useReducer } from "react";

interface Entry {
  about: string;
  value: unknown;
}

const entries = new Map<string, Entry>();

/** What is kept under `key`, only while the request still reads `about`. */
export function keptValue<T>(key: string, about: string): T | undefined {
  const entry = entries.get(key);
  return entry?.about === about ? (entry.value as T) : undefined;
}

export function keep<T>(key: string, about: string, value: T): void {
  entries.set(key, { about, value });
}

/** Drops what is kept under `prefix` for requests not in `open`: answered, or gone. */
export function keepOnly(prefix: string, open: readonly string[]): void {
  const stillOpen = new Set(open.map((id) => prefix + id));
  for (const key of entries.keys()) {
    if (key.startsWith(prefix) && !stillOpen.has(key)) entries.delete(key);
  }
}

/**
 * `useState` that outlives the component: `start()` until something is set for this `key` and
 * `about`.
 */
export function useKept<T>(key: string, about: string, start: () => T): [T, (next: T) => void] {
  const [, redraw] = useReducer((count: number) => count + 1, 0);
  const set = (next: T) => {
    keep(key, about, next);
    redraw();
  };
  return [keptValue<T>(key, about) ?? start(), set];
}
