// The tool pages' data: one snapshot per tool in a module-level store (not React
// context), so the tab row in the header and the page in `main` read the same data
// without a provider mounted above them (plan decision 1). The store keeps a
// tool's snapshot after its page closes: the tab words and a return visit show
// the last data at once.
import { useSyncExternalStore } from "react";
import type { ActivityPage, PageRead } from "../../../api";
import { appendOlder, EMPTY_SNAPSHOT, mergeRead } from "./mergeRead";
import type { ToolPageSnapshot } from "./mergeRead";

const snapshots = new Map<string, ToolPageSnapshot>();
const listeners = new Set<() => void>();
let version = 0;

function changed(): void {
  version += 1;
  listeners.forEach((listener) => listener());
}

/** `tool`'s snapshot; an empty one when it was never read. */
export function readSnapshot(tool: string): ToolPageSnapshot {
  return snapshots.get(tool) ?? EMPTY_SNAPSHOT;
}

/** Folds a page read for `tool` into the store. */
export function applyRead(tool: string, read: PageRead, now: number): void {
  const prev = readSnapshot(tool);
  const next = mergeRead(prev, read, now);
  if (next === prev) return;
  snapshots.set(tool, next);
  changed();
}

/** Adds the older activity rows asked for with `before` to `tool`'s snapshot. */
export function appendActivity(tool: string, page: ActivityPage, before: string): void {
  snapshots.set(tool, appendOlder(readSnapshot(tool), page, before));
  changed();
}

/** Calls `listener` whenever any snapshot changes; returns the unsubscribe. */
export function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** `tool`'s snapshot, kept live. */
export function useToolPageSnapshot(tool: string): ToolPageSnapshot {
  return useSyncExternalStore(
    subscribe,
    () => readSnapshot(tool),
    () => readSnapshot(tool),
  );
}

/** A number that moves whenever any snapshot does (for memoising across tools). */
export function useSnapshotVersion(): number {
  return useSyncExternalStore(
    subscribe,
    () => version,
    () => version,
  );
}

/** Forgets every snapshot (tests). */
export function clearSnapshots(): void {
  snapshots.clear();
  changed();
}
