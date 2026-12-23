// The mock console's fake run of a board button: how the whiteboard's state
// changes and what the server says when done. Split out of mock-server.mjs,
// which owns the live state and swaps in the board this returns.
import { BOARD_FACTS, BOARD_ITEMS, offlineBoard } from "../mock-state.mjs";
import { boardResult, boardStep, boardView } from "./mock-actions.mjs";

const FIT_ACTIONS = new Set(["board.outline", "board.fit"]);

/**
 * Run a board action against `board`, like the real whiteboard would.
 * @param {object} board The current /api/state `board` block (not changed).
 * @param {{action: string, name?: string, saves: object[], oldWhiteboard: boolean}} run
 *   The action and its save name, this run's saves, and `--old-whiteboard`.
 * @returns {{board: object, result: string}} The new board block and the done words.
 */
export function runBoardAction(board, { action, name, saves, oldWhiteboard }) {
  // `whiteboard stop` closes the projector page: the daemon is gone until a board call restarts it.
  if (action === "board.stop") return { board: offlineBoard(), result: "Whiteboard stopped." };
  // A board command starts the whiteboard (the whiteboard CLI does) if it was off.
  // (it brings the facts back too, unless this is an older build that sends none).
  const facts = oldWhiteboard || board.online ? {} : BOARD_FACTS;
  const next = { ...board, ...facts, online: true, saves };
  const step = boardStep(action, name);
  // An older build keeps reporting no view or count, whatever is loaded.
  if (!oldWhiteboard) {
    // Like the whiteboard: under the night view a board waits hidden until it ends.
    // A fit action only draws the outline or refits: the view stays as it is.
    if (next.view !== "night" && !FIT_ACTIONS.has(action)) next.view = boardView(step);
    // A loaded save puts its items up; the other board actions keep what is there.
    if (action === "board.load") next.itemCount = BOARD_ITEMS;
    else next.itemCount ??= 0;
  }
  // A calibrate or realign lines everything up; a fit finds the board's edges.
  if (action === "board.calibrate" || action === "board.realign") {
    Object.assign(next, { calibrated: true, fitted: true });
  }
  if (action === "board.fit") next.fitted = true;
  return { board: next, result: boardResult(step, name) };
}
