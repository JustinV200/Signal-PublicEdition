// A callback that keeps one identity and runs what the last render gave it, for a memoised child.
import { useCallback, useEffect, useRef } from "react";

/** The stable form of `callback`. For event handlers: not to be called during a render. */
export function useLatest(callback: () => void): () => void {
  const latest = useRef(callback);
  useEffect(() => {
    latest.current = callback;
  });
  return useCallback(() => latest.current(), []);
}
