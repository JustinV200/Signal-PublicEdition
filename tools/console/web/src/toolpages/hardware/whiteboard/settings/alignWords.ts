// The words of the Whiteboard's `Line up the board` steps (pure): the status line worked out
// from the shell's `board` slice, why the later steps are off, and the step texts. Plain words,
// each state also a Mark shape, never colour alone.
import type { BoardState } from "../../../../api";
import { NIGHT_REASON, NIGHT_VIEW } from "../../../../state";
import type { MarkShape } from "../../../../ui";

export interface AlignStatus {
  shape: MarkShape;
  words: string;
}

/** The line above the steps, from the board slice; the first match wins. */
export function alignStatus(board: BoardState | undefined): AlignStatus {
  if (!board?.online) {
    return { shape: "half", words: "The whiteboard is off. Full calibrate turns it on." };
  }
  if (board.view === NIGHT_VIEW) return { shape: "half", words: NIGHT_REASON };
  if (board.camera === null && board.calibrated === null) {
    return { shape: "half", words: "No camera reported. Check the camera picture in step 1." };
  }
  if (board.calibrated === false) {
    return { shape: "cross", words: "Not lined up yet. Start at step 1." };
  }
  if (board.fitted === false) {
    return {
      shape: "half",
      words: "Calibrated, but the board's edges weren't found. Try step 4.",
    };
  }
  if (board.fitted === true) {
    return { shape: "check", words: "Lined up: calibrated and fitted to the board." };
  }
  return { shape: "check", words: "Calibrated." };
}

/** Why Show outline and Find edges again are off (`calibrate first`), or undefined. */
export function afterCalibrateReason(board: BoardState | undefined): string | undefined {
  return board?.calibrated === false ? "calibrate first" : undefined;
}

/** The steps: a title, the words under it. The buttons are the component's. */
export const STEP_WORDS = [
  {
    title: "Point the camera at the whole board.",
    body: "Pick it under Camera above and save, then check its picture shows the whole board.",
  },
  {
    title: "Calibrate.",
    body: "Markers flash on the board for about a second while the camera finds them, then it finds the board's edges by itself.",
  },
  {
    title: "Check the outline.",
    body: "Shows the board's outline for 10 seconds. It should sit right on the board's edges.",
  },
  {
    title: "If the outline is off, find the edges again.",
    body: "Clear magnets and papers off the board's frame first. Still off after that? Ask Main in the chat box to fit the corners by hand.",
  },
] as const;

/** Under the steps. */
export const STEPS_NOTE =
  "Moved something only a little? Realign whiteboard at the top of the page is quicker and keeps your drawings in place.";
