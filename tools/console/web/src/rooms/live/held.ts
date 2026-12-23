// What must outlive a panel that unmounts (a code shown once): a module-level map with
// listeners, in this window's memory only.
import { useSyncExternalStore } from "react";

/** A new store, one value per key; keep it at module level. */
export function createHeldStore<T>() {
  const values = new Map<string, T>();
  const listeners = new Set<() => void>();
  let keys: readonly string[] = [];

  const subscribe = (listener: () => void) => {
    listeners.add(listener);
    return () => void listeners.delete(listener);
  };
  const changed = () => {
    // A new array only when the set of keys changed, so `useKeys` doesn't redraw for a value.
    if (keys.length !== values.size || keys.some((key) => !values.has(key))) {
      keys = [...values.keys()];
    }
    for (const listener of listeners) listener();
  };
  const get = (key: string): T | null => values.get(key) ?? null;
  const allKeys = () => keys;

  return {
    get,
    set(key: string, value: T): void {
      values.set(key, value);
      changed();
    },
    clear(key: string): void {
      if (values.delete(key)) changed();
    },
    keys: allKeys,
    /** The value under `key`, redrawing when it changes. */
    use(key: string): T | null {
      const read = () => get(key);
      return useSyncExternalStore(subscribe, read, read);
    },
    /** Every held key; the same array until the set changes. */
    useKeys(): readonly string[] {
      return useSyncExternalStore(subscribe, allKeys, allKeys);
    },
  };
}
