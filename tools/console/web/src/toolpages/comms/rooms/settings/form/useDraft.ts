// An edit not yet saved. It survives a tab switch (memory only), so typing is never lost.
import { createHeldStore } from "../../../../../rooms";
import type { Known } from "./known";

/** `base` is what the edit started from: a write that sends `was` sends this. */
export interface HeldEdit<T> {
  value: T;
  base: T;
}

export interface DraftView<T> {
  /** What the form shows: your edit, else the server's value; undefined while unknown. */
  value: T | undefined;
  base: T | undefined;
  isTouched: boolean;
  /** Someone else changed it while you were editing. */
  isStale: boolean;
}

export interface Draft<T> extends DraftView<T> {
  set(value: T): void;
  /** Keep your edit, on top of their newer value. It saves nothing. */
  keepMine(): void;
  discard(): void;
}

type Same<T> = (a: T, b: T) => boolean;

/** An edit that already is the server's value (your save arrived) counts as none. */
export function draftView<T>(
  held: HeldEdit<T> | null,
  known: Known<T>,
  same: Same<T> = Object.is,
): DraftView<T> {
  const current = known.kind === "known" ? known.value : undefined;
  const isKnown = known.kind === "known";
  const isTouched = held !== null && !(isKnown && same(held.value, current as T));
  if (!held || !isTouched) {
    return { value: current, base: current, isTouched: false, isStale: false };
  }
  const isStale = isKnown && !same(held.base, current as T);
  return { value: held.value, base: held.base, isTouched, isStale };
}

const edits = createHeldStore<HeldEdit<unknown>>();

/** `key` is `<room id>:<section>`, one per value being edited. */
export function useDraft<T>(key: string, known: Known<T>, same: Same<T> = Object.is): Draft<T> {
  const held = edits.use(key) as HeldEdit<T> | null;
  const view = draftView(held, known, same);
  const current = known.kind === "known" ? { value: known.value } : null;
  return {
    ...view,
    set(value) {
      // Back to what it was: nothing to keep.
      if (current && same(value, current.value)) return edits.clear(key);
      const base = view.isTouched ? held : current && { base: current.value };
      if (base) edits.set(key, { value, base: base.base });
    },
    keepMine() {
      if (held && current) edits.set(key, { value: held.value, base: current.value });
    },
    discard: () => edits.clear(key),
  };
}
