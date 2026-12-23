// A pick (a filter's value) kept in sessionStorage, so it survives a reload within the session
// (as the old Tasks view kept its Done toggle). Storage can be blocked, so reads and writes are
// guarded; a stored value that isn't one of `allowed` reads as the fallback.
import { useState } from "react";

/** `[value, setValue]`, persisted under `key`. */
export function useStoredPick<T extends string>(
  key: string,
  fallback: T,
  allowed: readonly T[],
): [T, (value: T) => void] {
  const [value, setValue] = useState<T>(() => {
    try {
      const stored = sessionStorage.getItem(key);
      return allowed.find((option) => option === stored) ?? fallback;
    } catch {
      return fallback;
    }
  });
  const set = (next: T) => {
    setValue(next);
    try {
      sessionStorage.setItem(key, next);
    } catch {
      // Storage is blocked: the pick still holds for this page load.
    }
  };
  return [value, set];
}
