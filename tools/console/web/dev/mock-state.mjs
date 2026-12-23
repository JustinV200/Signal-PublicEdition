// The mock backend's starting /api/state: the Claude session (mock-seed.mjs),
// Voice, the whiteboard and its saves, the models block, away, the open command and the look,
// shaped by mock-server.mjs's flags. Split out of mock-server.mjs, which
// keeps the live copy and changes it as buttons run.
import { mockModels } from "./mock-models.mjs";
import { awayBlock } from "./mock-pages.mjs";
import { OPEN_COMMAND } from "./session/mock-session.mjs";

const MS = { hour: 3_600_000, day: 86_400_000 };
const ago = (ms) => new Date(Date.now() - ms).toISOString();

// The whiteboard's saves. The real console reads them from the daemon, so an
// off whiteboard lists none; its view is `items` or `todo`, never a save name.
export const SAVES = [
  {
    name: "roadmap",
    updatedAt: ago(2 * MS.hour),
    description: "This quarter's milestones and who owns each.",
  },
  {
    name: "agent-task-grid",
    updatedAt: ago(MS.day),
    description: "Grid of the agents' tasks and their status, one cell each.",
    refresher: "tasks",
  },
  { name: "budget-notes", updatedAt: ago(3 * MS.day), description: null },
  { name: "garden-plan", updatedAt: null, description: "Beds and planting dates for spring." },
];
// Items on the board while a drawing or a loaded save is up (the daemon's `item_count`).
export const BOARD_ITEMS = 4;
// `--many-saves` adds this many plain saves, so the list outgrows the view.
const EXTRA_SAVES = 24;

/**
 * The whiteboard's saves for this run.
 * @param {boolean} manySaves `--many-saves`: SAVES plus EXTRA_SAVES plain made-up ones.
 * @returns {object[]} The saves, newest first.
 */
export function mockSaves(manySaves) {
  if (!manySaves) return SAVES;
  const extra = Array.from({ length: EXTRA_SAVES }, (_, i) => ({
    name: `sketch-${i + 1}`,
    updatedAt: ago((i + 4) * MS.day),
    description: null,
  }));
  return [...SAVES, ...extra];
}

/** The board block while the daemon is down: no saves, no view, null facts. */
export function offlineBoard() {
  return {
    saves: [],
    view: null,
    itemCount: null,
    online: false,
    pagesConnected: null,
    camera: null,
    calibrated: null,
    fitted: null,
    stage: null,
    error: null,
  };
}

// The daemon's facts while it is up (the new `board` fields; an older build sends none of them).
export const BOARD_FACTS = {
  pagesConnected: 1,
  camera: "1920x1080 via msmf",
  calibrated: true,
  fitted: true,
  stage: { width: 1066, height: 720 },
};

const OLD_BUILD_FACTS = {
  pagesConnected: null,
  camera: null,
  calibrated: null,
  fitted: null,
  stage: null,
};

// `--wb-align`: the up board's camera facts for the calibration steps' states.
const ALIGN_FACTS = {
  uncalibrated: { calibrated: false, fitted: false },
  unfitted: { calibrated: true, fitted: false },
  nocamera: { camera: null, calibrated: null, fitted: null },
};

/** `--hw-voice`: the hub's starting state (`running`, `starting`, `stopped` or `external`). */
function voiceFor(mode) {
  if (mode === "stopped") return { running: false, phase: "off", startedBy: null };
  if (mode === "starting") return { running: true, phase: "starting", startedBy: "console" };
  if (mode === "external") return { running: true, phase: "listening", startedBy: "external" };
  return { running: true, phase: "listening", startedBy: "console" };
}

/**
 * The state the mock starts with.
 *
 * @param {{away?: string, whiteboardOff: boolean, oldWhiteboard: boolean,
 *   emptyBoard: boolean, night: boolean, saves: object[], voiceMode?: string,
 *   boardError?: boolean, align?: string, ceiling?: string, theme?: string,
 *   highContrast?: boolean}} flags From the command line:
 *   `--away`'s mode, the whiteboard switches, `--hw-voice` / `--hw-board-error`, `--wb-align`
 *   (`uncalibrated`, `unfitted` or `nocamera`: the up board's camera facts) and `--ceiling`
 *   (mock-models: none, haiku ... fable or unreadable); `saves` from mockSaves.
 * @returns {object} A fresh /api/state body.
 */
export function startState(flags) {
  const { away, whiteboardOff, oldWhiteboard, emptyBoard, night, saves } = flags;
  // itemCount: null when the daemon is down or (an older build) sends none; 0 is an empty board.
  const itemCount = whiteboardOff || oldWhiteboard ? null : emptyBoard ? 0 : BOARD_ITEMS;
  return {
    voice: voiceFor(flags.voiceMode),
    board: whiteboardOff
      ? offlineBoard()
      : {
          saves: flags.boardError ? [] : saves,
          view: oldWhiteboard ? null : night ? "night" : "items",
          itemCount,
          online: true,
          ...(oldWhiteboard ? OLD_BUILD_FACTS : BOARD_FACTS),
          ...ALIGN_FACTS[flags.align],
          // The daemon answered, but not with its status: no saves, and the words.
          error: flags.boardError ? "its daemon answered, but not with its status" : null,
        },
    // The model strip's block (signal_console.models); POST /api/models changes it.
    models: mockModels(flags.ceiling),
    away: awayBlock(away),
    openCommand: OPEN_COMMAND,
    // The saved look (`--theme`, `--high-contrast`); mock-server.mjs keeps it at the last pick.
    appearance: { theme: flags.theme ?? "quiet-desk", highContrast: Boolean(flags.highContrast) },
  };
}
