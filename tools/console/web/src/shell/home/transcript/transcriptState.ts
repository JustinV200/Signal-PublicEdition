// The transcript view's data and the three ways a page changes it (first page, a newer page
// appended, an older page prepended). Pure, so the cap and the offsets are testable without React.
import type { TranscriptEntry, TranscriptPage } from "../../../api";

/** The most entries kept; an append past it drops the oldest (`Show earlier` brings them back). */
export const MAX_KEPT_ENTRIES = 1500;

export interface TranscriptView {
  /** `loading`: nothing read yet; `missing`: no log on disk yet; `ready`: entries (maybe none). */
  phase: "loading" | "ready" | "missing";
  /** The last failed read in words; null when the last read worked. */
  error: string | null;
  kind: string;
  description: string;
  finished: boolean;
  start: number;
  end: number;
  hasEarlier: boolean;
  prompt: TranscriptEntry | null;
  entries: TranscriptEntry[];
  /** How many entries were ever added at the end (what the follow pill counts; a prepend isn't one). */
  tailCount: number;
}

export const LOADING_VIEW: TranscriptView = {
  phase: "loading",
  error: null,
  kind: "",
  description: "",
  finished: false,
  start: 0,
  end: 0,
  hasEarlier: false,
  prompt: null,
  entries: [],
  tailCount: 0,
};

/** The view after the opening read: `missing` when the subagent has no log yet. */
export function fromFirstPage(page: TranscriptPage): TranscriptView {
  if (!page.found) return { ...LOADING_VIEW, phase: "missing" };
  return {
    phase: "ready",
    error: null,
    kind: page.kind,
    description: page.description,
    finished: page.finished,
    start: page.start,
    end: page.end,
    hasEarlier: page.hasEarlier,
    prompt: page.prompt,
    entries: page.entries,
    tailCount: page.entries.length,
  };
}

/** A newer page added at the end; the oldest entries go when the cap is passed. */
export function appendPage(view: TranscriptView, page: TranscriptPage): TranscriptView {
  if (!page.found) return view;
  const all = [...view.entries, ...page.entries];
  let dropped = Math.max(0, all.length - MAX_KEPT_ENTRIES);
  // One log line can hold several entries: never keep half of one (Show earlier re-reads it whole).
  const cutOffset = all[dropped - 1]?.offset;
  while (dropped > 0 && dropped < all.length && all[dropped]?.offset === cutOffset) dropped++;
  const entries = dropped > 0 ? all.slice(dropped) : all;
  return {
    ...view,
    error: null,
    finished: page.finished,
    prompt: page.prompt ?? view.prompt,
    end: page.end,
    entries,
    tailCount: view.tailCount + page.entries.length,
    // After a drop, what lies before the first kept entry is read again from its offset.
    hasEarlier: dropped > 0 ? true : view.hasEarlier,
    start: dropped > 0 && entries[0] ? entries[0].offset : view.start,
  };
}

/** An older page added at the front (`Show earlier`). */
export function prependPage(view: TranscriptView, page: TranscriptPage): TranscriptView {
  if (!page.found) return view;
  return {
    ...view,
    error: null,
    start: page.start,
    hasEarlier: page.hasEarlier,
    entries: [...page.entries, ...view.entries],
  };
}
