// A tiny external store for Needs you: the last data read, the last error's words, and the
// loader the mounted feed registered (so any control can ask for a fresh read). Module-level
// because Home's list, the tab's count and (later) the phone all read the one feed.
import type { NeedsYouData } from "../../api";
import { keepOnly } from "../../kept";

export interface FeedSnapshot {
  /** The last good read; kept through a failed one. Null before the first. */
  data: NeedsYouData | null;
  /** The last failure's words; null after a good read. */
  error: string | null;
}

let snapshot: FeedSnapshot = { data: null, error: null };
let loader: (() => void) | null = null;
const listeners = new Set<() => void>();

function publish(next: FeedSnapshot): void {
  snapshot = next;
  listeners.forEach((listener) => listener());
}

/** For useSyncExternalStore. */
export function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** The current snapshot (the same object until something changes). */
export function getSnapshot(): FeedSnapshot {
  return snapshot;
}

/** A good read: stores it and clears the error. */
export function setData(data: NeedsYouData): void {
  // Half-typed answers to waits that are answered or gone are dropped. A cut list doesn't say
  // which are gone. Refs are `W<n>`, so the prefix leaves the job questions' alone.
  if (data.more === 0) {
    const open = data.items.map((item) => item.ref.slice(1));
    keepOnly("answer:W", open);
  }
  publish({ data, error: null });
}

/** A failed read: keeps the last data and stores the words. */
export function setError(error: string): void {
  publish({ data: snapshot.data, error });
}

/** The mounted feed's read-now function (null while none is mounted). */
export function setLoader(next: (() => void) | null): void {
  loader = next;
}

/** Reads now through the mounted feed; nothing when none is mounted. */
export function loadNow(): void {
  loader?.();
}
