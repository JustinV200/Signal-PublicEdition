// The mock console's run of a button (POST /api/action), split out of mock-server.mjs: one
// action per lock (voice, board, sleep) at a time with the server's 409 words, then `running`,
// and after `actionMs` the state change and `done` (or `failed`). `--hw-action-fail <action>`
// ends that action's run `failed` so a screen check can show the failed outcome with Retry and
// Dismiss. mock-server.mjs owns the live `state` object this changes in place.
import { actionEcho, BUSY_WORDS } from "./mock-actions.mjs";
import { currentSleepMock, wakeAtError } from "../toolpages/mock-sleep.mjs";
import { runBoardAction } from "./mock-board.mjs";

// What a forced failure says.
const FORCED_FAILURE = "the mock was asked to fail this";

/**
 * The handler for POST /api/action, bound to the mock's shared pieces.
 * @param {object} deps `state` (the live /api/state), `saves`, `emit`, `emitDelivery`,
 *   `newId`, `now`, `json`, `actionMs`, `oldWhiteboard` and `failAction` (an action name,
 *   or undefined).
 * @returns {(res: object, action: string, actionArgs?: object) => void} The handler.
 */
export function makeActionHandler(deps) {
  const { state, saves, emit, emitDelivery, newId, now, json, actionMs, oldWhiteboard } = deps;
  // Like the real server: one action per lock at a time, 409 for a second.
  const busyLocks = new Set();

  // What the fake run changes and says; an `error` means it fails.
  function applyAction(action, actionArgs) {
    if (action === deps.failAction) return { error: FORCED_FAILURE };
    if (action === "voice.start") {
      if (state.voice.running) return { error: "Voice is already running" };
      state.voice = { running: true, phase: "listening", startedBy: "console" };
      emit("voice", { id: newId("v"), kind: "note", at: now(), text: "Voice started" });
      return { result: "Voice is running." };
    }
    if (action === "voice.stop") {
      state.voice = { running: false, phase: "off", startedBy: null };
      return { result: "Voice stopped." };
    }
    if (action.startsWith("sleep.")) return currentSleepMock().run(action, actionArgs?.wakeAt);
    const { board, result } = runBoardAction(state.board, {
      action,
      name: actionArgs?.name,
      saves,
      oldWhiteboard,
    });
    state.board = board;
    return { result };
  }

  return function handleAction(res, action, actionArgs) {
    const name = actionArgs?.name;
    const echo = actionEcho(action, name, actionArgs?.wakeAt);
    if (!echo) return json(res, 400, { error: "unknown action" });
    if (action === "board.load" && !saves.some((save) => save.name === name)) {
      return json(res, 400, { error: "board.load needs the name of a current saved board" });
    }
    // Like the server: a wake time sleepmode doesn't read is refused before anything runs.
    const wakeError = action === "sleep.on" ? wakeAtError(actionArgs?.wakeAt) : null;
    if (wakeError) return json(res, 400, { error: wakeError });
    const lock = action.split(".")[0];
    if (busyLocks.has(lock)) return json(res, 409, { error: BUSY_WORDS[lock] });
    busyLocks.add(lock);
    const id = newId("m");
    emit("message", { id, role: "you", kind: "action", at: now(), text: echo });
    emitDelivery(id, "running");
    json(res, 202, { id });
    setTimeout(() => {
      busyLocks.delete(lock);
      const { result, error } = applyAction(action, actionArgs);
      emit("state", state);
      if (error) emitDelivery(id, "failed", error);
      else emit("delivery", { id: newId("d"), messageId: id, status: "done", result });
    }, actionMs);
  };
}
