// A server snapshot for the state tests: voice off and the board fields a test
// gives (saves by name, view, online, item count); and main's tree node.
import type { AgentNode, AgentTree, BoardState, ServerState } from "../../src/api";

/** The board fields only a live whiteboard reports, all unknown. */
export const NO_FACTS = {
  pagesConnected: null,
  camera: null,
  calibrated: null,
  fitted: null,
  stage: null,
  error: null,
};

/** A snapshot whose board is `board` over an online, empty whiteboard. */
export function serverState(board: Partial<BoardState> = {}): ServerState {
  return {
    voice: { running: false, phase: null, startedBy: null },
    board: { saves: [], view: "items", itemCount: null, online: true, ...NO_FACTS, ...board },
    models: null,
    away: null,
    openCommand: null,
    appearance: null,
  };
}

/** A tree with main (live and idle unless `fields` say otherwise) and no managers. */
export function mainTree(fields: Partial<AgentNode> = {}): AgentTree {
  const main: AgentNode = {
    id: "main-1",
    role: "main",
    name: "main",
    state: "idle",
    isLive: true,
    model: "claude-opus-5-5",
    source: null,
    modelLabel: null,
    modelWhy: null,
    named: null,
    modelSwitch: null,
    costUsd: 0,
    ctxPct: null,
    progressPct: null,
    task: "",
    branch: null,
    error: "",
    queuedCount: 0,
    waitsTurn: false,
    activity: null,
    idleSince: null,
    pinned: false,
    unread: 0,
    mark: { state: "unmarked" },
    needsOwnerAt: null,
    subagents: [],
    ...fields,
  };
  return { main, managers: [] };
}

/** Saves with just names, in server order. */
export function savesNamed(...names: string[]): BoardState["saves"] {
  return names.map((name) => ({ name, updatedAt: null, description: null, refresher: null }));
}
