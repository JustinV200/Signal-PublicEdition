// Where focus goes when the owner moves between panes. Pure; usePaneFocus.ts does it. Focus
// that left the page for any other reason is useFocusRescue.ts's.

interface PaneChange {
  /** The new pane's key; null when the list (or the empty pane) shows. */
  key: string | null;
  isRoom: boolean;
  isStacked: boolean;
  /** Focus is on something outside the page's View (the chat box): a late reply leaves it. */
  isElsewhere?: boolean;
}

export function focusMove(change: PaneChange): "list" | "pane" | "stay" {
  const { key, isRoom, isStacked, isElsewhere = false } = change;
  if (isElsewhere) return "stay";
  if (key === null) return isStacked ? "list" : "stay";
  // Side by side, a room opened from the list keeps focus on its row.
  return isRoom && !isStacked ? "stay" : "pane";
}

/** Focus is on something outside the View. On nothing, or on `body`, isn't somewhere else. */
export function isOutside<T>(active: T | null, body: T, root: { contains(node: T): boolean }) {
  return active !== null && active !== body && !root.contains(active);
}

/** The first of `wanted` that has a row; null for none. */
export function pickRow(
  rows: readonly string[],
  wanted: readonly (string | null)[],
): string | null {
  return wanted.find((id): id is string => id !== null && rows.includes(id)) ?? null;
}
