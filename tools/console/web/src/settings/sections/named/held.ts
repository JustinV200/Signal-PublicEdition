// A value held outside React, so it outlives the page showing it: the open form and the list.

export interface Held<State> {
  get: () => State;
  /** Changes some fields and tells whoever listens. */
  set: (patch: Partial<State>) => void;
  /** For useSyncExternalStore; returns the unsubscribe. */
  subscribe: (listener: () => void) => () => void;
}

/** Holds `initial` until it is changed. */
export function createHeld<State extends object>(initial: State): Held<State> {
  let state = initial;
  const listeners = new Set<() => void>();
  return {
    get: () => state,
    set: (patch) => {
      state = { ...state, ...patch };
      for (const listener of listeners) listener();
    },
    subscribe: (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}
