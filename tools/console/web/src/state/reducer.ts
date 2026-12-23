// The console's single reducer: session auth, connection, server snapshot,
// the task list, the message stream with local delivery status (its row
// transitions are in chat/rows.ts), the agents slice (agents/: the tree,
// whether the daemon answers, streamed replies, approvals, the target), the questions slice (questions/:
// the waiting queue and the dialog's hidden flag), the voice feed, the console's health
// checks, the public edition's update status, how fresh the data is (and the
// Refresh button's tick), the setup wizard's page, drafts and picks, the
// console tour's stop, UI mode, and the new shell's tool page, tool switches
// and UI choices.
import { NOT_SIGNED_IN } from "../api";
import type { ServerEvent, ServerState } from "../api";
import { boardIndexOf, boardRowKey, boardRows, IDLE_ROW_KEY } from "./boards";
import { claudeLink } from "./claude";
import { findAgent, finishStream, initialAgents, reduceAgentEvent } from "./agents";
import type { AgentsState } from "./agents";
import { acceptSend, addRow, markChatSeen } from "./chat";
import { updateById, upsertSorted } from "./dedupe";
import { initialQuestions, reduceQuestionAction, reduceQuestionEvent } from "./questions";
import type { AppState, Auth, Connection, StoreAction, View } from "./types";

/** The views a `#v=` link may open (a tool's page needs a tool: `#t=`). */
export const VIEWS: readonly View[] = ["home", "system", "setup"];
/** Where the console opens. */
export const HOME_VIEW: View = "home";

/** The views a running tour follows onto: the new tour's Home and Settings stops. */
const TOUR_FOLLOW_VIEWS = new Set<View>(["home", "system"]);

export const initialState: AppState = {
  auth: "checking",
  signOutReason: null,
  openCommand: null,
  connection: { status: "connecting" },
  server: null,
  tasks: null,
  busySince: null,
  messages: [],
  chatSeenCount: 0,
  openedAt: null,
  voiceFeed: [],
  view: HOME_VIEW,
  boardKey: IDLE_ROW_KEY,
  helpOpen: false,
  syncedAt: null,
  refreshTick: 0,
  health: { checks: null, error: null, loading: false },
  healthTick: 0,
  updates: null,
  updatesTick: 0,
  setupTool: null,
  setupCheck: null,
  setupPage: null,
  setupDrafts: {},
  tourStop: null,
  agents: initialAgents,
  questions: initialQuestions,
  toolPage: null,
  toolSwitches: null,
  uiPrefs: null,
  schedulesChanged: null,
  showTick: 0,
};

function applySnapshot(state: AppState, server: ServerState): AppState {
  // The command is cached so the page can still show it while the server is down.
  return { ...state, server, openCommand: server.openCommand ?? state.openCommand };
}

/**
 * When main was first seen working (kept while it works), else null. Busy only while the
 * daemon's tree says so (a sent request reads `sent` until main starts), and never for a
 * main that isn't running: its last turn will never end.
 */
function mainBusySince(agents: AgentsState, previous: number | null, now: number): number | null {
  const main = agents.tree?.main ?? null;
  const isWorking = main?.state === "working" && claudeLink(main) === "linked";
  return isWorking ? (previous ?? now) : null;
}

/** The new connection; a retry while still offline keeps when the outage began. */
function nextConnection(previous: Connection, next: Connection): Connection {
  if (next.status === "offline" && previous.status === "offline")
    return { ...next, since: Math.min(previous.since, next.since) };
  return next;
}

/**
 * The sign-out reason after an auth change. Signing in clears it. A focus retry carries
 * no key, so the server's plain "not signed in" (or no reason, as while checking) keeps
 * the more specific reason it followed, e.g. an expired key.
 */
function nextSignOutReason(previous: string | null, auth: Auth, reason?: string): string | null {
  if (auth === "in") return null;
  if (reason === undefined || reason === NOT_SIGNED_IN) return previous ?? reason ?? null;
  return reason;
}

function applyServerEvent(state: AppState, event: ServerEvent, now: number): AppState {
  switch (event.type) {
    case "state":
      return applySnapshot(state, event.data);
    case "tasks":
      // A full snapshot each time, like `state`.
      return { ...state, tasks: event.data };
    case "message": {
      // First-wins dedupe keeps a local row's delivery/origin through the server echo.
      const next = addRow(state, event.data);
      const key = event.data.streamKey;
      // The finished reply replaces its streamed text.
      return key ? { ...next, agents: finishStream(next.agents, key) } : next;
    }
    case "delivery": {
      const { messageId, status, error, result } = event.data;
      // Applying a replayed delivery again is a no-op, so no event-id bookkeeping is
      // needed; one for a message we never saw (replay cut mid-stream) changes nothing.
      // settledAt keeps the first outcome's time, so a replay never restarts the strip's 30 s.
      const isSettled = status === "done" || status === "failed";
      return {
        ...state,
        messages: updateById(state.messages, messageId, (m) => ({
          ...m,
          delivery: status,
          error,
          result,
          settledAt: m.settledAt ?? (isSettled ? now : undefined),
        })),
      };
    }
    case "voice":
      return { ...state, voiceFeed: upsertSorted(state.voiceFeed, event.data) };
    case "note":
      // Console notices live in the chat stream as their own row kind.
      return addRow(state, { ...event.data, role: "console", kind: "note" });
    case "schedules": {
      const seq = (state.schedulesChanged?.seq ?? 0) + 1;
      return { ...state, schedulesChanged: { tool: event.data.tool, seq } };
    }
    case "show": {
      // An agent the tree doesn't have (gone, or not read yet) opens Main, never a blank chat.
      const node = findAgent(state.agents.tree, event.data.agent);
      const target = node && node.role !== "main" ? node.id : null;
      // showTick tells Home to close an open subagent transcript, which would hide the chat.
      const showTick = state.showTick + 1;
      return { ...openView(state, "home"), agents: { ...state.agents, target }, showTick };
    }
    case "question":
    case "question_resolved": {
      const { questions, note } = reduceQuestionEvent(state.questions, event, now);
      const next = { ...state, questions };
      // A Note says why a question this page didn't answer went away (in the asker's conversation).
      return note ? addRow(next, { ...note, role: "console", kind: "note" }) : next;
    }
    // The Rooms screens hear these on api/rooms' bus; the store keeps nothing of them.
    case "room.chat":
    case "room.agent":
    case "room.typing":
    case "room.receipt":
    case "room.presence":
    case "room.working":
    case "room.changed":
    case "room.unread":
    case "room.notice":
      return state;
    default: {
      // The agent events; a part whose message already arrived takes no more text.
      const isFinished = (key: string) => state.messages.some((row) => row.streamKey === key);
      const agents = reduceAgentEvent(state.agents, event, now, isFinished);
      return { ...state, agents, busySince: mainBusySince(agents, state.busySince, now) };
    }
  }
}

/** Pure state transition. `now` rides on server actions so the reducer never reads the clock. */
export function reduce(state: AppState, action: StoreAction): AppState {
  switch (action.type) {
    case "auth":
      return {
        ...state,
        auth: action.auth,
        signOutReason: nextSignOutReason(state.signOutReason, action.auth, action.reason),
        openCommand: action.openCommand ?? state.openCommand,
      };
    case "connection":
      return { ...state, connection: nextConnection(state.connection, action.connection) };
    case "server":
      if (action.event.type.startsWith("room.")) return state;
      // The first one (the sign-in snapshot, or the stream's own) comes before any replay.
      return applyServerEvent(
        { ...state, openedAt: state.openedAt ?? action.now },
        action.event,
        action.now,
      );
    case "sendStarted":
      return { ...state, messages: upsertSorted(state.messages, action.message) };
    case "sendAccepted":
      return acceptSend(state, action.tempId, action.id);
    case "sendFailed":
      return {
        ...state,
        messages: updateById(state.messages, action.tempId, (m) => ({
          ...m,
          delivery: "failed",
          error: action.error,
        })),
      };
    case "view":
      return openView(state, action.view);
    case "chatSeen":
      return markChatSeen(state);
    case "boardSelect":
      return { ...state, boardKey: action.key };
    case "boardCursorMove":
      return { ...state, boardKey: movedBoardKey(state, action.delta) };
    case "help":
      return { ...state, helpOpen: action.open };
    case "alive":
      return { ...state, syncedAt: action.at };
    case "refresh":
      return { ...state, refreshTick: state.refreshTick + 1 };
    case "health":
      return { ...state, health: action.health };
    case "recheckHealth":
      return { ...state, healthTick: state.healthTick + 1 };
    case "updates":
      return { ...state, updates: action.updates };
    case "recheckUpdates":
      return { ...state, updatesTick: state.updatesTick + 1 };
    case "openSetup":
      // The wizard's own `tool: null` (the jump is done) keeps the check and the page;
      // a new jump replaces both.
      return {
        ...state,
        view: "setup",
        setupTool: action.tool,
        setupCheck: action.check ?? (action.tool === null ? state.setupCheck : null),
        setupPage: action.tool === null ? state.setupPage : `tool:${action.tool}`,
        tourStop: null,
      };
    case "setupPage":
      return { ...state, setupPage: action.page };
    case "setupDraft":
      return withDraft(state, action.key, action.text);
    case "target":
      return { ...state, agents: { ...state.agents, target: action.agent } };
    case "openTool":
      return { ...openView(state, "tool"), toolPage: action.tool };
    case "toolSwitches":
      return { ...state, toolSwitches: action.rows };
    case "uiPrefs":
      return { ...state, uiPrefs: action.prefs };
    case "questionSending":
    case "questionStale":
    case "questionClosed":
    case "questionsHidden":
      return { ...state, questions: reduceQuestionAction(state.questions, action) };
    case "tour":
      // Starting or moving the tour opens its stop and closes Help: the two show one at a time.
      if (action.stop === null) return { ...state, tourStop: null };
      return { ...openView(state, action.stop), tourStop: action.stop, helpOpen: false };
  }
}

/**
 * `view` opened. A Fix's check belongs to the visit it opened, so leaving Setup drops it.
 * A running tour follows a tab that is one of its Home or Settings stops; another tab keeps
 * its last stop.
 */
function openView(state: AppState, view: View): AppState {
  const isStop = state.tourStop !== null && TOUR_FOLLOW_VIEWS.has(view);
  return {
    ...state,
    view,
    setupCheck: view === "setup" ? state.setupCheck : null,
    tourStop: isStop ? view : state.tourStop,
  };
}

/** A new draft for `key`, or none (null). */
function withDraft(state: AppState, key: string, text: string | null): AppState {
  const drafts = { ...state.setupDrafts };
  if (text === null) delete drafts[key];
  else drafts[key] = text;
  return { ...state, setupDrafts: drafts };
}

// Up/Down from the selected row (the idle row when its board is gone), held to the list.
function movedBoardKey(state: AppState, delta: number): string {
  const rows = boardRows(state.server);
  const index = boardIndexOf(rows, state.boardKey) + delta;
  return boardRowKey(rows[Math.max(0, Math.min(index, rows.length - 1))]);
}
