// The row buttons' actions (ds7 2.4): Run now, Pause, Resume, Delete, Cancel (a wait), Remove and
// Set up again (a tool's or setup's own schedule); `performRow.ts` does each. Each reports `pending` while it runs, re-reads the
// page when it worked, and keeps a refusal as `failed: <words>` under its row. `act` never
// throws, so a confirm can await it. A queued run shows its note until a later read brings a
// different last run.
import { useCallback, useState } from "react";
import type { ScheduleRow } from "../../data/types";
import { performRowVerb } from "./performRow";
import type { RowVerb } from "./performRow";

/** A Run now that was accepted: when, and the last run the row showed then. */
export interface QueuedRun {
  at: number;
  lastAt: string | null;
}

export interface RowActions {
  /** The verb running on each row (by key). */
  pending: ReadonlyMap<string, RowVerb>;
  /** A refusal's words per row. */
  failed: ReadonlyMap<string, string>;
  queued: ReadonlyMap<string, QueuedRun>;
  /** Runs `verb` on `row`; resolves when it is done, worked or not. */
  act: (row: ScheduleRow, verb: RowVerb) => Promise<void>;
  /** Runs `verb` on each of `rows` one after another (setup writes are exclusive), then re-reads once if any worked. Never throws. */
  actAll: (rows: readonly ScheduleRow[], verb: RowVerb) => Promise<void>;
}

/** `map` with `key` set to `value`, or removed when `value` is undefined. */
function changed<T>(
  map: ReadonlyMap<string, T>,
  key: string,
  value: T | undefined,
): Map<string, T> {
  const next = new Map(map);
  if (value === undefined) next.delete(key);
  else next.set(key, value);
  return next;
}

/** The actions for the list; `refresh` re-reads the page after one that worked. */
export function useRowActions(refresh: () => void): RowActions {
  const [pending, setPending] = useState<ReadonlyMap<string, RowVerb>>(new Map());
  const [failed, setFailed] = useState<ReadonlyMap<string, string>>(new Map());
  const [queued, setQueued] = useState<ReadonlyMap<string, QueuedRun>>(new Map());

  /** Does one verb with the bookkeeping; true when it worked. Doesn't re-read. */
  const runOne = useCallback(async (row: ScheduleRow, verb: RowVerb): Promise<boolean> => {
    setPending((map) => changed(map, row.key, verb));
    setFailed((map) => changed(map, row.key, undefined));
    try {
      await performRowVerb(row, verb);
      if (verb === "run") {
        setQueued((map) =>
          changed(map, row.key, { at: Date.now(), lastAt: row.lastRun?.at ?? null }),
        );
      }
      return true;
    } catch (error) {
      setFailed((map) =>
        changed(map, row.key, error instanceof Error ? error.message : String(error)),
      );
      return false;
    } finally {
      setPending((map) => changed(map, row.key, undefined));
    }
  }, []);

  const act = useCallback(
    async (row: ScheduleRow, verb: RowVerb) => {
      if (await runOne(row, verb)) refresh();
    },
    [runOne, refresh],
  );

  const actAll = useCallback(
    async (rows: readonly ScheduleRow[], verb: RowVerb) => {
      let isAnyDone = false;
      for (const row of rows) isAnyDone = (await runOne(row, verb)) || isAnyDone;
      if (isAnyDone) refresh();
    },
    [runOne, refresh],
  );

  return { pending, failed, queued, act, actAll };
}
