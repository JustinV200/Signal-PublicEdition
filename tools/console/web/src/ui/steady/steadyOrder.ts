// The order a tree group keeps while the pointer or focus is in it (pure, so it is tested alone):
// rows already shown stay where they are, rows that left disappear at once, new rows join at the
// end. Home's tree uses it so a row never jumps away from under the cursor.

/**
 * @param shownIds The ids in the order they are on screen now.
 * @param nextIds The ids the daemon's order wants, with any new or removed ones.
 * @returns `shownIds` without the ids that left, then the new ids in `nextIds` order.
 */
export function steadyOrder(shownIds: readonly string[], nextIds: readonly string[]): string[] {
  const wanted = new Set(nextIds);
  const kept = shownIds.filter((id) => wanted.has(id));
  const known = new Set(kept);
  return [...kept, ...nextIds.filter((id) => !known.has(id))];
}
