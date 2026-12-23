// The Whiteboard page's actions and which button group each outcome belongs to. Every group's
// outcome hook gets the whole set, so the page's next action of any kind replaces the last
// outcome (ds6 spec 0); the `isSlot` predicates then pick which group shows it.
import type { ActionName } from "../../../api";
import type { ActionOrigin } from "../shared/outcomeFor";

/** Every action the page can run. */
export const WHITEBOARD_ACTIONS: ReadonlySet<ActionName> = new Set([
  "board.load",
  "board.update",
  "board.todo",
  "board.idle",
  "board.realign",
  "board.calibrate",
  "board.outline",
  "board.fit",
  "board.stop",
]);

/** The head's buttons: Realign whiteboard and Full calibrate. */
export const isHeadSlot = (origin: ActionOrigin) =>
  origin.action === "board.realign" || origin.action === "board.calibrate";

/** The calibration steps in the side form (a calibrate outcome shows here and at the head). */
const STEPS_ACTIONS: ReadonlySet<string> = new Set([
  "board.calibrate",
  "board.outline",
  "board.fit",
]);
export const isStepsSlot = (origin: ActionOrigin) => STEPS_ACTIONS.has(origin.action);

/** Advanced's Stop whiteboard. */
export const isStopSlot = (origin: ActionOrigin) => origin.action === "board.stop";

/** Where the head's confirm question belongs (a board row uses its own key). */
export const HEAD_KEY = "head";

/** Where the steps' confirm question belongs. */
export const STEPS_KEY = "steps";
