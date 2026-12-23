// The chat log's row transitions: adding a message or note row (and counting
// whether the owner has seen it), marking every row seen, and swapping a local
// send's temp id for the server's. reducer.ts calls these; they are pure.
import { toMs } from "../../time";
import { upsertSorted } from "../dedupe";
import type { AppState, LocalMessage } from "../types";

/** A row that can be new to the owner: a reply, an unprompted reply or a note, never their own. */
function isNewsRow(message: LocalMessage): boolean {
  return message.role !== "you";
}

/** Reply and note rows the owner hasn't seen yet: Home's and the window title's `N new`. */
export function chatNewCount(state: AppState): number {
  return Math.max(0, state.messages.filter(isNewsRow).length - state.chatSeenCount);
}

// Adds a message or note row (a repeated id changes nothing). The server replays its
// history on every connect: a row stamped before the page's first server event was
// there before the page opened, so it counts as seen; the ones after it are new.
export function addRow(state: AppState, row: LocalMessage): AppState {
  const messages = upsertSorted(state.messages, row);
  const isAdded = messages.length > state.messages.length;
  const isHistory = state.openedAt === null || toMs(row.at) < state.openedAt;
  const seen = isAdded && isNewsRow(row) && isHistory ? 1 : 0;
  return { ...state, messages, chatSeenCount: state.chatSeenCount + seen };
}

// Chat is open at the bottom: every news row so far is seen. Unchanged state when
// nothing is new, so the scroll handler's repeat dispatches don't re-render.
export function markChatSeen(state: AppState): AppState {
  const total = state.messages.filter(isNewsRow).length;
  return total === state.chatSeenCount ? state : { ...state, chatSeenCount: total };
}

// The POST reply may arrive after the SSE echo: then the echo already holds the
// real id, so drop the temp row and move its origin/delivery onto the echo.
export function acceptSend(state: AppState, tempId: string, id: string): AppState {
  const temp = state.messages.find((m) => m.id === tempId);
  if (!temp) return state;
  const echo = state.messages.find((m) => m.id === id);
  const merged: LocalMessage = {
    ...(echo ?? temp),
    id,
    localId: tempId,
    origin: temp.origin,
    delivery: echo?.delivery ?? temp.delivery,
  };
  const others = state.messages.filter((m) => m.id !== tempId && m.id !== id);
  return { ...state, messages: upsertSorted(others, merged) };
}
