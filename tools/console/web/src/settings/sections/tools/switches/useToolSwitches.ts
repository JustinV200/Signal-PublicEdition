// The Tools section's switches: reads GET /api/tools/switches, flips Active and Show
// tab through POST, and keeps what each row says about it (a note under the row, or a
// question first when turning a tool off would stop others). The server runs `setup
// active` and reloads the agents; this only asks and words the result. A flip shows its
// new state at once (`optimistic`, with `switching…` while `pending`), takes the changed
// rows from the POST's own answer (no re-read) and rolls back with a note if it fails.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { getToolSwitches, setToolSwitch, UnauthorizedError } from "../../../../api";
import type { ToolSwitchRequest, ToolSwitchRow } from "../../../../api";
import { useStore } from "../../../../state";
import { mergeSwitchRows, runFlip } from "./switchFlow";
import { planActive } from "./switchWords";
import type { Names } from "./switchWords";

/** A turn-off waiting on the owner's say, because other tools need the tool. */
export interface OffQuestion {
  tool: string;
  dependents: string[];
}

/** The state a flip asked for, shown before the server answers. */
export interface OptimisticSwitch {
  active?: boolean;
  showTab?: boolean;
}

export interface ToolSwitches {
  /** Each switchable tool's row, by id; empty before the first read. */
  rows: ReadonlyMap<string, ToolSwitchRow>;
  /** Display names by tool id. */
  names: Names;
  /** Why the last read failed; null when it worked. A failed flip shows in its row's note. */
  error: string | null;
  /** The tools being switched now, by id (flips on different tools may overlap). */
  pending: Readonly<Record<string, true>>;
  /** What a tool's switches read while its flip is out (and until the next read). */
  optimistic: Readonly<Record<string, OptimisticSwitch>>;
  /** What the last flip of a tool did, in words, by tool id. */
  notes: Readonly<Record<string, string>>;
  question: OffQuestion | null;
  setActive: (tool: string, isOn: boolean) => void;
  setShowTab: (tool: string, isOn: boolean) => void;
  /** Answer the question: turn everything off, or keep the tool on. */
  answer: (turnOffAll: boolean) => void;
}

/** `record` without `key`. */
function without<T>(record: Readonly<Record<string, T>>, key: string): Record<string, T> {
  return Object.fromEntries(Object.entries(record).filter(([name]) => name !== key));
}

/**
 * The switches' state and actions.
 *
 * @param onChanged Called after Active changed, so the health list re-reads (a held copy).
 * @param reloadKey Re-reads the rows when it changes (the status's checkedAt).
 */
export function useToolSwitches(onChanged: () => void, reloadKey: unknown): ToolSwitches {
  const { dispatch } = useStore();
  const [list, setList] = useState<ToolSwitchRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<Record<string, true>>({});
  const [optimistic, setOptimistic] = useState<Record<string, OptimisticSwitch>>({});
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [question, setQuestion] = useState<OffQuestion | null>(null);
  // The latest rows for a flip that finishes later (its callback holds an older list).
  const listRef = useRef(list);
  useEffect(() => {
    listRef.current = list;
  }, [list]);
  const rows = useMemo(() => new Map(list.map((row) => [row.id, row])), [list]);
  const names = useMemo(() => new Map(list.map((row) => [row.id, row.name])), [list]);

  const fail = useCallback(
    (failure: unknown) => {
      if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      setError(failure instanceof Error ? failure.message : String(failure));
    },
    [dispatch],
  );

  useEffect(() => {
    let cancelled = false;
    getToolSwitches()
      .then((fresh) => {
        if (cancelled) return;
        setList(fresh);
        setOptimistic({});
        setError(null);
        // The tab row follows at once: the store holds the server's real rows (ds1 3.3).
        dispatch({ type: "toolSwitches", rows: fresh });
      })
      .catch((failure: unknown) => {
        if (!cancelled) fail(failure);
      });
    return () => {
      cancelled = true;
    };
  }, [reloadKey, fail, dispatch]);

  const flip = useCallback(
    async (body: ToolSwitchRequest) => {
      const asked: OptimisticSwitch = {};
      if (body.active !== undefined) asked.active = body.active;
      if (body.showTab !== undefined) asked.showTab = body.showTab;
      setPending((old) => ({ ...old, [body.tool]: true }));
      setOptimistic((old) => ({ ...old, [body.tool]: { ...old[body.tool], ...asked } }));
      setQuestion(null);
      const { note, failure, rows } = await runFlip(
        setToolSwitch,
        body,
        names.get(body.tool) ?? body.tool,
        names,
      );
      if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      // A failed flip leaves the rows as they were: it says why where it was made.
      setNotes((old) => ({ ...old, [body.tool]: note }));
      if (failure) {
        // Roll back: drop what it asked for (a later flip's own entry would be re-set by it).
        setOptimistic((old) => without(old, body.tool));
      } else {
        setError(null);
        // The POST answered with the changed rows: no re-read.
        const merged = mergeSwitchRows(listRef.current, rows);
        setList(merged);
        dispatch({ type: "toolSwitches", rows: merged });
        if (body.active !== undefined) onChanged();
      }
      setPending((old) => without(old, body.tool));
    },
    [names, onChanged, dispatch],
  );

  const setActive = useCallback(
    (tool: string, isOn: boolean) => {
      const row = rows.get(tool);
      if (!row) return;
      const plan = planActive(row, isOn);
      if ("question" in plan) setQuestion({ tool, dependents: plan.question });
      else void flip(plan.request);
    },
    [rows, flip],
  );

  const answer = useCallback(
    (turnOffAll: boolean) => {
      const asked = question;
      setQuestion(null);
      if (asked && turnOffAll) void flip({ tool: asked.tool, active: false, withDependents: true });
    },
    [question, flip],
  );

  const setShowTab = useCallback(
    (tool: string, isOn: boolean) => void flip({ tool, showTab: isOn }),
    [flip],
  );

  return {
    rows,
    names,
    error,
    pending,
    optimistic,
    notes,
    question,
    setActive,
    setShowTab,
    answer,
  };
}
