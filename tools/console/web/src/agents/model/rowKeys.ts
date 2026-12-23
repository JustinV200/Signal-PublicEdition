// Where an arrow, Home or End key moves focus among the model menu's rows. Pure.

/** The row `key` moves to from `index` of `count` rows, stopping at the ends; null for other keys. */
export function nextRow(key: string, index: number, count: number): number | null {
  if (key === "ArrowUp") return Math.max(0, index - 1);
  if (key === "ArrowDown") return Math.min(count - 1, index + 1);
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  return null;
}
