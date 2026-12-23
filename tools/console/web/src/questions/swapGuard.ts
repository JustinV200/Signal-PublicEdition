// What a click or key meant for one thing must not do to the next: for a moment after an open
// sheet goes or changes, what it covered, and the dialog that took its place, ignore them.

/** How long they are ignored. */
const SWAP_GUARD_MS = 1000;

/** Whether input is still ignored after a change at `changedAt` (the guard's clock, ms; null: no change). */
function isSwapGuarded(changedAt: number | null, now: number): boolean {
  return changedAt !== null && now - changedAt < SWAP_GUARD_MS;
}

/** One dock's guard, told which question's dialog is open after each render. */
export interface SheetGuard {
  /** @param id the question whose dialog is open now; null when none is. */
  onSheet: (id: string | null) => void;
  /** An open dialog went or changed: ignore input on what it covered. */
  isCovered: () => boolean;
  /** Another question's dialog took an open one's place: the new one ignores input. */
  isSwappedIn: () => boolean;
}

/**
 * A guard with nothing open yet. `clock` gives ms that only ever rise, so a phone whose time
 * is set back can't leave the guard on.
 */
export function makeSheetGuard(clock: () => number = () => performance.now()): SheetGuard {
  let openId: string | null = null;
  let goneAt: number | null = null;
  let swappedAt: number | null = null;
  return {
    onSheet: (id) => {
      if (id === openId) return;
      if (openId !== null) goneAt = clock();
      // Opening with nothing before it has no click to misplace.
      swappedAt = openId !== null && id !== null ? goneAt : null;
      openId = id;
    },
    isCovered: () => isSwapGuarded(goneAt, clock()),
    isSwappedIn: () => isSwapGuarded(swappedAt, clock()),
  };
}
