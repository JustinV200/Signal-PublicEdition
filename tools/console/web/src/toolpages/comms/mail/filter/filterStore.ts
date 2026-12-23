// Where the mail filter is kept: this browser's localStorage (tool pages are desktop-only, so the
// PC's browser is the viewer), read once and cached. The one place that touches storage; blocked
// or missing storage still works for the page load. The frame reads it through
// `mailActivityFilter` to filter Recent activity too.
import { useSyncExternalStore } from "react";
import type { ActivityFilter, ActivityFilterSource } from "../../..";
import { ALL_MAIL, keepActivityRow, parseMailFilter } from "./filterModel";
import type { MailFilter } from "./filterModel";
import { filterWords } from "./filterWords";

const STORAGE_KEY = "signal-console-mail-filter";

// Module state: the filter read once from storage, and who to tell when it changes.
let cached: MailFilter | null = null;
const listeners = new Set<() => void>();

/** The filter now; the same object until it changes (React re-renders forever otherwise). */
export function readMailFilter(): MailFilter {
  if (cached) return cached;
  try {
    cached = parseMailFilter(JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null"));
  } catch {
    cached = ALL_MAIL; // blocked or missing storage, or a stored value that isn't JSON
  }
  return cached;
}

/** Keep `filter` (this page load at least) and tell the subscribers. */
export function saveMailFilter(filter: MailFilter): void {
  cached = filter;
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(filter));
  } catch {
    // Blocked storage: the choice lasts until the page reloads.
  }
  listeners.forEach((listener) => listener());
}

/** Call `onChange` on every save; returns the unsubscribe. */
export function subscribeMailFilter(onChange: () => void): () => void {
  listeners.add(onChange);
  return () => void listeners.delete(onChange);
}

/** The filter, re-rendering the caller when it changes. */
export function useMailFilter(): MailFilter {
  return useSyncExternalStore(subscribeMailFilter, readMailFilter, readMailFilter);
}

// The frame's view of `cached`, built once per filter object so `current()` is stable.
let activityFor: { filter: MailFilter; view: ActivityFilter | null } | null = null;

/** The frame's view of the same filter: null for ALL_MAIL, else its words and the row test. */
export const mailActivityFilter: ActivityFilterSource = {
  subscribe: subscribeMailFilter,
  current: () => {
    const filter = readMailFilter();
    if (activityFor?.filter !== filter) {
      const isAll = filter.account === null && filter.direction === "both";
      activityFor = {
        filter,
        view: isAll
          ? null
          : { words: filterWords(filter), keep: (row) => keepActivityRow(filter, row) },
      };
    }
    return activityFor.view;
  },
};
