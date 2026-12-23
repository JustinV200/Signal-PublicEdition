// Folds a page read into what the frame already holds, part by part: a good
// part replaces its data and clears its error; a failed part keeps the last
// data and records why (the sheet then says `Not updating`); an absent part is
// left untouched. Pure, so the "keeps old rows" rules are tested without a page.
import type {
  ActivityPage,
  PagePart,
  PagePartName,
  PageRead,
  PageSettingRow,
  PartError,
  StatusData,
} from "../../../api";
import { partError } from "../../../api";

/** One part as the frame holds it. */
export interface PartState<T> {
  /** The last good data; null before the first good read. */
  data: T | null;
  /** Why the last read failed; null when it worked. */
  error: PartError | null;
  /** Epoch ms of the last good read; null before one. */
  at: number | null;
}

/** All five parts of one tool's page. */
export interface ToolPageSnapshot {
  status: PartState<StatusData>;
  settings: PartState<PageSettingRow[]>;
  activity: PartState<ActivityPage>;
  view: PartState<unknown>;
  advanced: PartState<unknown>;
}

const EMPTY_PART = { data: null, error: null, at: null };

/** A page never read. */
export const EMPTY_SNAPSHOT: ToolPageSnapshot = {
  status: EMPTY_PART,
  settings: EMPTY_PART,
  activity: EMPTY_PART,
  view: EMPTY_PART,
  advanced: EMPTY_PART,
};

/** `part` folded into `prev`; `prev` itself when the read didn't carry the part. */
function mergePart<T>(
  prev: PartState<T>,
  part: PagePart<T> | undefined,
  now: number,
  merge: (old: T | null, fresh: T) => T = (_old, fresh) => fresh,
): PartState<T> {
  if (!part) return prev;
  if (!part.ok) return { ...prev, error: part.error };
  return { data: merge(prev.data, part.data), error: null, at: now };
}

/**
 * The newest rows of a poll in front of the older rows "Show 20 more" fetched earlier, so
 * a 10 s poll never throws away the history the owner opened. A poll that doesn't reach the
 * held rows replaces them: the rows in between would never load otherwise.
 */
function keepOlderRows(old: ActivityPage | null, fresh: ActivityPage): ActivityPage {
  const oldest = fresh.rows.at(-1)?.at;
  if (!old || oldest === undefined) return fresh;
  // `more` with every held row older than the poll's last: there may be rows in between.
  if (fresh.more && (old.rows[0]?.at ?? "") < oldest) return fresh;
  const older = old.rows.filter((row) => row.at < oldest);
  return older.length === 0 ? fresh : { rows: [...fresh.rows, ...older], more: old.more };
}

/** `read` folded into `prev` at time `now`. */
export function mergeRead(prev: ToolPageSnapshot, read: PageRead, now: number): ToolPageSnapshot {
  return {
    status: mergePart(prev.status, read.status, now),
    settings: mergePart(prev.settings, read.settings, now),
    activity: mergePart(prev.activity, read.activity, now, keepOlderRows),
    view: mergePart(prev.view, read.view, now),
    advanced: mergePart(prev.advanced, read.advanced, now),
  };
}

/**
 * Older activity rows (Show 20 more) added after the rows already held. `before` is the time
 * the page was asked with: if the oldest held row changed while it loaded, the page no longer
 * follows on and is dropped.
 */
export function appendOlder(
  prev: ToolPageSnapshot,
  page: ActivityPage,
  before: string,
): ToolPageSnapshot {
  const held = prev.activity.data;
  if (!held || held.rows.at(-1)?.at !== before) return prev;
  const rows = [...held.rows, ...page.rows.filter((row) => row.at < before)];
  return { ...prev, activity: { ...prev.activity, data: { rows, more: page.more } } };
}

/** A read in which every asked part failed with `words`: for a request that never got an answer. */
export function failedRead(parts: readonly PagePartName[], words: string): PageRead {
  return Object.fromEntries(
    parts.map((name) => [name, { ok: false, error: partError(words) }]),
  ) as PageRead;
}
