// How many option rows the open list shows (ds2 4.1): as many as fit the room
// above the box, between 3 and 8.

export const MAX_POP_ROWS = 8;
export const MIN_POP_ROWS = 3;

interface PopRowsInput {
  /** Room for rows: the space under the head, minus the sheet's own chrome. */
  roomPx: number;
  rowPx: number;
  total: number;
  /** The list will show "+ N more" (the slash list). */
  hasMoreLine: boolean;
}

const fit = (roomPx: number, rowPx: number) =>
  Math.min(MAX_POP_ROWS, Math.max(MIN_POP_ROWS, Math.floor(roomPx / rowPx)));

/**
 * Rows the list shows. A list that will show "+ N more" gives up one row's
 * height for that line first; deciding it once (not by re-measuring) keeps
 * the count from flipping. Approximate when eyebrows take rows, as in the mockup.
 */
export function popRows({ roomPx, rowPx, total, hasMoreLine }: PopRowsInput): number {
  if (rowPx <= 0) return MAX_POP_ROWS;
  const rows = fit(roomPx, rowPx);
  return hasMoreLine && total > rows ? fit(roomPx - rowPx, rowPx) : rows;
}
