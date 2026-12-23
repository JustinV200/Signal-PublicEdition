// The hidden-run ids as React state, backed by the browser's storage (display only).
import { useState } from "react";
import type { Run } from "../parse";
import { loadHiddenRuns, saveHiddenRuns, withHidden, withoutHidden } from "./hiddenRuns";

export interface HiddenRuns {
  hidden: ReadonlySet<string>;
  /** Hides `ids` (one row's Hide, or Hide all failed). */
  hide: (ids: readonly string[]) => void;
  unhide: (id: string) => void;
}

/** The hidden ids, read once from storage, and writes that save and update them. `runs` is the
 *  list now, used to prune ids of runs that no longer exist. */
export function useHiddenRuns(runs: readonly Run[]): HiddenRuns {
  const [hidden, setHidden] = useState(loadHiddenRuns);
  const commit = (next: string[]) => {
    saveHiddenRuns(next);
    setHidden(new Set(next));
  };
  return {
    hidden,
    hide: (ids) => commit(withHidden(hidden, ids, runs)),
    unhide: (id) => commit(withoutHidden(hidden, id, runs)),
  };
}
