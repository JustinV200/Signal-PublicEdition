// The Whiteboard page's facts in words (ds6 spec 2): the facts line under the head and the
// Advanced block's rows. Numbers and words, never a colour. Pure; every input is the shell's
// `board` slice, which the server already checked.
import type { BoardState } from "../../../api";

/** One Advanced fact: label and value. */
export interface Fact {
  label: string;
  value: string;
}

const KIOSK_NOTE = "none · the daemon reopens its kiosk every 30 s";
const MORNING_RUN_WORDS = "keynotes, then the to-do list";
const FIT_WORDS = "fitted to the board";
const NO_FIT_WORDS = "the projector's, no fit";
const PROJECTOR_STAGE = "1280×720";

const plural = (count: number, one: string, many: string) => `${count} ${count === 1 ? one : many}`;

/** `1 projector page · 0 items drawn · camera live, calibrated`; "" while the whiteboard is off. */
export function factsLine(board: BoardState | undefined): string {
  if (!board?.online) return "";
  const parts: string[] = [];
  if (board.pagesConnected !== null) {
    parts.push(
      board.pagesConnected === 0
        ? "no projector page"
        : plural(board.pagesConnected, "projector page", "projector pages"),
    );
  }
  parts.push(
    board.itemCount === null
      ? "items unknown"
      : `${plural(board.itemCount, "item", "items")} drawn`,
  );
  if (board.camera === null) parts.push("no camera");
  else if (board.calibrated === null) parts.push("camera live");
  else parts.push(board.calibrated ? "camera live, calibrated" : "camera live, not calibrated");
  return parts.join(" · ");
}

/** The `RunTimes` setting's value as `06:00, 18:00`; "" when it isn't a list or text. */
function timesText(runTimes: unknown): string {
  if (Array.isArray(runTimes))
    return runTimes.filter((time) => typeof time === "string").join(", ");
  return typeof runTimes === "string" ? runTimes : "";
}

function boardSize(board: BoardState): string {
  if (!board.stage) return "unknown";
  const size = `${board.stage.width}×${board.stage.height}`;
  return board.fitted ? `${size} board px · ${FIT_WORDS}` : `${PROJECTOR_STAGE} · ${NO_FIT_WORDS}`;
}

/**
 * The Advanced block's facts: daemon, projector page, camera, board size, morning run.
 *
 * @param board The shell's board slice (undefined before its first state).
 * @param runTimes The `RunTimes` setting's value, if the settings were read.
 */
export function advancedFacts(board: BoardState | undefined, runTimes: unknown): Fact[] {
  const online = board?.online === true;
  const times = timesText(runTimes);
  let camera = "none";
  if (online && board.camera) {
    camera = `${board.camera} · ${board.calibrated ? "calibrated" : "not calibrated"}`;
  }
  let pages = "not running";
  if (online) {
    pages = board.pagesConnected === null ? "unknown" : KIOSK_NOTE;
    if (board.pagesConnected) pages = `${board.pagesConnected} connected`;
  }
  return [
    {
      label: "Daemon",
      value: online
        ? "running · a board call started it"
        : "not running · the next board call starts it",
    },
    { label: "Projector page", value: pages },
    { label: "Camera", value: camera },
    { label: "Board size", value: online ? boardSize(board) : "unknown" },
    { label: "Morning run", value: times ? `${times} · ${MORNING_RUN_WORDS}` : "not set" },
  ];
}
