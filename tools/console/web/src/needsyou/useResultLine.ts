// The one result line under the Needs you head: what the last action did, in words. A new
// result replaces it; it clears itself after RESULT_MS.
import { useCallback, useEffect, useState } from "react";
import type { ResultWords } from "./words";

/** How long a result stays before it clears itself. */
const RESULT_MS = 20_000;

export interface ResultLine extends ResultWords {
  /** The batch to undo (Done or Snooze); null for none. */
  undoOp: string | null;
}

/** The current result and `show` to replace it. */
export function useResultLine() {
  const [result, setResult] = useState<ResultLine | null>(null);
  const show = useCallback(
    (words: ResultWords, undoOp: string | null = null) => setResult({ ...words, undoOp }),
    [],
  );
  const clear = useCallback(() => setResult(null), []);
  useEffect(() => {
    if (!result) return;
    const timer = setTimeout(clear, RESULT_MS);
    return () => clearTimeout(timer);
  }, [result, clear]);
  return { result, show };
}
