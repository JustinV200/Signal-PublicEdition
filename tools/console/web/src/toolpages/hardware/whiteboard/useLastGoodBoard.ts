// Keeps the last board slice that had no error, so the error state can draw its rows under
// `Not updating` (ds6 spec 2). Held in state and updated while rendering (React's own
// pattern for a value derived from props), not in a ref.
import { useState } from "react";
import type { BoardState } from "../../../api";

/** The board to draw (the newest good one) and the current error words, or null. */
export function useLastGoodBoard(board: BoardState | undefined): {
  board: BoardState | undefined;
  error: string | null;
} {
  const [good, setGood] = useState(board?.error === null ? board : undefined);
  if (board && board.error === null && board !== good) setGood(board);
  return { board: good ?? board, error: board?.error ?? null };
}
