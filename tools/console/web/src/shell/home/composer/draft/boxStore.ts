// What a composer's box holds, kept outside the component so a send can write
// its result back into the box it came from, mounted or not. In memory only,
// never browser storage: a draft is private.
import type { ComposerMessage } from "../seam";
import type { Picked } from "../send/slashDraft";

/** What stopped the last send; `retry` is null for a refusal, which retrying won't change. */
export interface Problem {
  words: string;
  retry: ComposerMessage | null;
}

export interface BoxState {
  draft: string;
  picked: Picked | null;
  problem: Problem | null;
  pending: boolean;
}

export interface BoxStore {
  /** The same object until the next `set`. */
  get(): BoxState;
  set(patch: Partial<BoxState>): void;
  /** Returns the unsubscribe. */
  subscribe(listener: () => void): () => void;
}

const EMPTY: BoxState = { draft: "", picked: null, problem: null, pending: false };

/** A new empty box; `onIdle` hears, after each change, whether nothing would be lost by dropping it. */
export function createBox(onIdle?: (isIdle: boolean) => void): BoxStore {
  let state = EMPTY;
  const listeners = new Set<() => void>();
  const report = () => {
    const holdsNothing = !state.draft && !state.picked && !state.problem && !state.pending;
    onIdle?.(holdsNothing && listeners.size === 0);
  };
  return {
    get: () => state,
    set: (patch) => {
      state = { ...state, ...patch };
      listeners.forEach((listener) => listener());
      report();
    },
    subscribe: (listener) => {
      listeners.add(listener);
      report();
      return () => {
        listeners.delete(listener);
        report();
      };
    },
  };
}

const boxes = new Map<string, BoxStore>();

/**
 * What `sent` going out takes from its box: the draft and pick, only while the box still holds
 * it. Words typed meanwhile stay.
 */
export function sentPatch(box: BoxState, sent: string): Partial<BoxState> {
  return box.draft.trim() === sent ? { draft: "", picked: null } : {};
}

/**
 * The box for `key` (a room's thread, Home's, a tool page's strip); dropped once it is empty,
 * not sending and not on screen.
 */
export function boxFor(key: string): BoxStore {
  const kept = boxes.get(key);
  if (kept) return kept;
  const box: BoxStore = createBox((isIdle) => {
    // A dropped box that is subscribed to again (a remount) goes back in.
    if (!isIdle && !boxes.has(key)) boxes.set(key, box);
    else if (isIdle && boxes.get(key) === box) boxes.delete(key);
  });
  boxes.set(key, box);
  return box;
}
