// The list's filters, counts and summary line (ds7 2.1). Pure. The two filters are a source and
// a state; an error row belongs to its source and matches only `All states` (no row is read-only
// now: every row can be edited and ended).
import { displayName, STATE_LOOK } from "./rowWords";
import type { ListRow, RowState, ScheduleRow, SourceKind } from "./types";
import { shortWhen } from "./whenWords";

export type SourceFilter = "all" | SourceKind;
export type StateFilter = "all" | RowState;

/** The Source select's options, in order. */
export const SOURCE_FILTERS: ReadonlyArray<{ value: SourceFilter; word: string }> = [
  { value: "all", word: "All sources" },
  { value: "scheduler", word: "Scheduler" },
  { value: "agent", word: "Agents" },
  { value: "tool", word: "Tools" },
  { value: "setup", word: "Setup" },
];

/** The State select's options, in order. */
export const STATE_FILTERS: ReadonlyArray<{ value: StateFilter; word: string }> = [
  { value: "all", word: "All states" },
  ...(
    ["scheduled", "watching", "paused", "blocked", "ended", "missing", "on", "notRunning"] as const
  ).map((state) => ({ value: state, word: STATE_LOOK[state].word })),
];

/** Rows shown at first and added by `Show N more`. */
export const PAGE_ROWS = 30;

/** Where the two picks are kept for the session. */
export const STORAGE_KEYS = {
  source: "signal.scheduler.source",
  state: "signal.scheduler.state",
} as const;

/** The states the summary line counts, in order (`on` and `missing` are setup rows' own). */
const SUMMARY_STATES = [
  "scheduled",
  "watching",
  "paused",
  "blocked",
  "ended",
  "notRunning",
] as const;

/** The state filters `row` answers to: its state; an error row has none. */
export function rowFilterStates(row: ListRow): StateFilter[] {
  return row.kind === "error" ? [] : [row.state];
}

/** The rows that pass both filters. */
export function filterRows(rows: ListRow[], source: SourceFilter, state: StateFilter): ListRow[] {
  return rows.filter(
    (row) =>
      (source === "all" || row.source === source) &&
      (state === "all" || rowFilterStates(row).includes(state)),
  );
}

/** How many rows each option of the two selects would show. */
export function filterCounts(rows: ListRow[]): {
  source: Record<SourceFilter, number>;
  state: Record<StateFilter, number>;
} {
  const count = (source: SourceFilter, state: StateFilter) =>
    filterRows(rows, source, state).length;
  return {
    source: Object.fromEntries(
      SOURCE_FILTERS.map(({ value }) => [value, count(value, "all")]),
    ) as Record<SourceFilter, number>,
    state: Object.fromEntries(
      STATE_FILTERS.map(({ value }) => [value, count("all", value)]),
    ) as Record<StateFilter, number>,
  };
}

/** `9 rows · 6 scheduled · 2 watching · 1 paused · next 08:00 Morning brief` (zero counts dropped). */
export function summaryLine(rows: ListRow[], now: Date): string {
  const schedules = rows.flatMap((row) => (row.kind === "row" ? [row] : []));
  const parts = [`${schedules.length} ${schedules.length === 1 ? "row" : "rows"}`];
  for (const state of SUMMARY_STATES) {
    const count = schedules.filter((row) => row.state === state).length;
    if (count > 0) parts.push(`${count} ${STATE_LOOK[state].word.toLowerCase()}`);
  }
  const soonest = soonestRun(schedules);
  if (soonest)
    parts.push(`next ${shortWhen(new Date(soonest.nextRun), now)} ${displayName(soonest.row)}`);
  return parts.join(" · ");
}

/** `rows` with the row of `key` moved to the front (as it is when `key` is null or not there). */
export function pinFirst(rows: ListRow[], key: string | null): ListRow[] {
  const pinned = rows.find((row) => row.key === key);
  return pinned ? [pinned, ...rows.filter((row) => row !== pinned)] : rows;
}

/** The row with the earliest next run, with that time; null when none has one. */
function soonestRun(rows: ScheduleRow[]): { row: ScheduleRow; nextRun: number } | null {
  let best: { row: ScheduleRow; nextRun: number } | null = null;
  for (const row of rows) {
    const time = row.nextRun ? new Date(row.nextRun).getTime() : Number.NaN;
    if (Number.isFinite(time) && (best === null || time < best.nextRun))
      best = { row, nextRun: time };
  }
  return best;
}
