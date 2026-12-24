// The list on the page. A change that worked is shown at once and then the list is read again,
// so a failed or slow read never leaves the text from before the change up for editing.
import { useEffect, useSyncExternalStore } from "react";
import { getNamedManagers } from "../../../api";
import type { NamedManager, NamedManagerList } from "../../../api";
import { createHeld } from "./held";

export interface ListState {
  /** null until a good read. A failed read keeps the last one. */
  list: NamedManagerList | null;
  /** Why the last read failed. */
  error: string | null;
  isReading: boolean;
}

const NOT_READ: ListState = { list: null, error: null, isReading: true };
const held = createHeld(NOT_READ);
// Only the newest read may answer: a change and a page switch count too.
let newest = 0;

/** Reads the list. Resolves true when this read's answer is the one shown; never rejects. */
export async function readList(): Promise<boolean> {
  const mine = ++newest;
  held.set({ isReading: true });
  try {
    const list = await getNamedManagers();
    if (mine !== newest) return false;
    held.set({ list, error: null, isReading: false });
    return true;
  } catch (failure) {
    const error = failure instanceof Error ? failure.message : String(failure);
    if (mine === newest) held.set({ error, isReading: false });
    return false;
  }
}

function applyThenRead(change: (list: NamedManagerList) => NamedManagerList | null) {
  const { list } = held.get();
  held.set({ list: list && change(list) });
  // It also drops a read that began before the change.
  return readList();
}

/** Shows a saved manager; null (its reply made no sense) drops the list until it is read. */
export function applySaved(saved: NamedManager | null): Promise<boolean> {
  return applyThenRead((list) => {
    if (!saved) return null;
    const isKnown = list.managers.some((manager) => manager.id === saved.id);
    const managers = isKnown
      ? list.managers.map((manager) => (manager.id === saved.id ? saved : manager))
      : [...list.managers, saved];
    return { ...list, managers };
  });
}

/** Drops a deleted manager's row. */
export function applyDeleted(id: string): Promise<boolean> {
  return applyThenRead((list) => ({
    ...list,
    managers: list.managers.filter((manager) => manager.id !== id),
  }));
}

/** After a restore: the good copy's managers aren't known until read; without a copy there are none. */
export function applyRestored(hasCopy: boolean): Promise<boolean> {
  return applyThenRead((list) => (hasCopy ? null : { ...list, managers: [], isUnreadable: false }));
}

/** The current state, outside React. */
export const listState = held.get;

/** The list, read when the page opens and forgotten when it closes. */
export function useList(): ListState {
  useEffect(() => {
    // A save answered after the page closed may have filled it again.
    held.set(NOT_READ);
    void readList();
    return () => {
      newest += 1;
      held.set(NOT_READ);
    };
  }, []);
  return useSyncExternalStore(held.subscribe, held.get, held.get);
}
