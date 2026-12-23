// Shape checks for server payloads. The backend is ours, but a response from
// a stale server or a proxy error page must not crash the UI, so every
// payload passes through here before it reaches the store.
import type {
  CeilingState,
  CheckLevel,
  ConsoleCheck,
  Delivery,
  DeliveryStatus,
  Message,
  ModelChoices,
  ModelPick,
  ModelsState,
  Note,
  ServerEvent,
  ServerState,
  VoiceEvent,
} from "./types";
import { parseAway } from "./parseDevices";
import { dictList, isDict, isTime, stringOr } from "./parseFields";
import type { Dict } from "./parseFields";
import { parseTasksPayload } from "./parseTasks";
import { parseAgentEvent, parseAppearance, parseReplyFields } from "./agents/parse";
import { parseQuestionEvent } from "./questions/parse";
import { parseModelSettings } from "./models/parse";
import { parseRoomEvent } from "./rooms/parse/events";

const CHECK_LEVELS: readonly CheckLevel[] = ["ok", "attention", "fail"];

function parsePick(value: unknown): ModelPick | null {
  if (!isDict(value)) return null;
  return { model: stringOr(value.model, null), effort: stringOr(value.effort, null) };
}

/** A list of strings or nulls; anything else in it becomes null (a harmless "unset" entry). */
function choiceList(value: unknown): (string | null)[] {
  return Array.isArray(value) ? value.map((item) => stringOr(item, null)) : [];
}

function parseChoices(value: unknown): ModelChoices {
  const dict = isDict(value) ? value : {};
  return { model: choiceList(dict.model), effort: choiceList(dict.effort) };
}

/** The ceiling block; null when missing or malformed (an older server). */
function parseCeiling(value: unknown): CeilingState | null {
  if (!isDict(value)) return null;
  return { ceiling: stringOr(value.ceiling, null), unreadable: value.unreadable === true };
}

/** The model strip's block; null when it is missing (an older server) or malformed. */
function parseModels(value: unknown): ModelsState | null {
  if (!isDict(value) || !isDict(value.orchestrator) || !isDict(value.choices)) return null;
  const { orchestrator, choices } = value;
  return {
    orchestrator: { next: parsePick(orchestrator.next) },
    agents: parseCeiling(value.agents),
    settings: parseModelSettings(value.settings),
    choices: {
      orchestrator: parseChoices(choices.orchestrator),
      agents: isDict(choices.agents) ? { ceiling: choiceList(choices.agents.ceiling) } : null,
    },
  };
}

/** Throws if `value` is not a `{id: string}` object; returns it typed. */
function requireId(value: unknown, what: string): Dict & { id: string } {
  if (!isDict(value) || typeof value.id !== "string") throw new Error(`${what}: missing id`);
  return value as Dict & { id: string };
}

/** Checks a GET /api/state body. Throws with a reason on a bad shape. */
export function parseServerState(value: unknown): ServerState {
  if (!isDict(value) || !isDict(value.voice) || !isDict(value.board))
    throw new Error("state: missing sections");
  const { voice, board } = value;
  const saves = Array.isArray(board.saves) ? board.saves : [];
  return {
    voice: {
      running: Boolean(voice.running),
      phase:
        typeof voice.phase === "string" ? (voice.phase as ServerState["voice"]["phase"]) : null,
      startedBy: typeof voice.startedBy === "string" ? voice.startedBy : null,
    },
    board: {
      saves: saves
        .filter((save): save is Dict => isDict(save) && typeof save.name === "string")
        .map((save) => ({
          name: save.name as string,
          updatedAt: isTime(save.updatedAt) ? save.updatedAt : null,
          description: typeof save.description === "string" ? save.description : null,
          refresher: stringOr(save.refresher, null),
        })),
      view: typeof board.view === "string" ? board.view : null,
      itemCount: typeof board.itemCount === "number" ? board.itemCount : null,
      online: Boolean(board.online),
      pagesConnected: typeof board.pagesConnected === "number" ? board.pagesConnected : null,
      camera: stringOr(board.camera, null),
      calibrated: typeof board.calibrated === "boolean" ? board.calibrated : null,
      fitted: typeof board.fitted === "boolean" ? board.fitted : null,
      stage: parseStage(board.stage),
      error: stringOr(board.error, null),
    },
    models: parseModels(value.models),
    away: parseAway(value.away),
    openCommand: stringOr(value.openCommand, null),
    appearance: isDict(value.appearance) ? parseAppearance(value.appearance) : null,
  };
}

/** The board's size when both sides are positive numbers, else null. */
function parseStage(value: unknown): { width: number; height: number } | null {
  if (!isDict(value)) return null;
  const { width, height } = value;
  const isSide = (side: unknown): side is number => typeof side === "number" && side > 0;
  return isSide(width) && isSide(height) ? { width, height } : null;
}

/** The `text` and `at` fields every stream row carries, with safe fallbacks. */
function textAt(dict: Dict): { text: string; at: string | number } {
  return {
    text: typeof dict.text === "string" ? dict.text : "",
    at: isTime(dict.at) ? dict.at : Date.now(),
  };
}

function parseMessage(value: unknown): Message {
  const dict = requireId(value, "message");
  return {
    id: dict.id,
    ...textAt(dict),
    role: dict.role === "you" ? "you" : "claude",
    kind: dict.kind === "action" ? "action" : "chat",
    ...parseReplyFields(dict),
  };
}

function parseNote(value: unknown): Note {
  const dict = requireId(value, "note");
  return { id: dict.id, ...textAt(dict), agent: stringOr(dict.agent, "") || undefined };
}

const TOOL_ID = /^[a-z0-9-]{1,64}$/;

/** A `schedules` event: its id and a tool id of the shape the registry uses. */
function parseSchedulesEvent(value: unknown): { id: string; tool: string } {
  const dict = requireId(value, "schedules");
  if (typeof dict.tool !== "string" || !TOOL_ID.test(dict.tool))
    throw new Error("schedules: bad tool id");
  return { id: dict.id, tool: dict.tool };
}

function parseShowEvent(value: unknown): { id: string; agent: string | null } {
  const dict = requireId(value, "show");
  return { id: dict.id, agent: stringOr(dict.agent, null) };
}

const DELIVERY_STATUSES: readonly DeliveryStatus[] = [
  "sent",
  "queued",
  "running",
  "done",
  "failed",
];

// An unknown status reads as `sent`, the most neutral word.
function parseDeliveryStatus(value: unknown): DeliveryStatus {
  return DELIVERY_STATUSES.find((status) => status === value) ?? "sent";
}

function parseDelivery(value: unknown): Delivery {
  const dict = requireId(value, "delivery");
  return {
    id: dict.id,
    // Newer servers give the delivery its own id plus `messageId`; older ones reuse the message id.
    messageId: typeof dict.messageId === "string" ? dict.messageId : dict.id,
    status: parseDeliveryStatus(dict.status),
    error: typeof dict.error === "string" ? dict.error : undefined,
    result: typeof dict.result === "string" ? dict.result : undefined,
  };
}

function parseVoiceEvent(value: unknown): VoiceEvent {
  const dict = requireId(value, "voice");
  const kind = dict.kind === "heard" || dict.kind === "said" ? dict.kind : "note";
  return { id: dict.id, kind, ...textAt(dict) };
}

/** Parses one SSE event by name. Returns null for names this UI does not know. */
export function parseServerEvent(name: string, json: string): ServerEvent | null {
  const value: unknown = JSON.parse(json);
  switch (name) {
    case "state":
      return { type: "state", data: parseServerState(value) };
    case "tasks":
      return { type: "tasks", data: parseTasksPayload(value) };
    case "message":
      return { type: "message", data: parseMessage(value) };
    case "delivery":
      return { type: "delivery", data: parseDelivery(value) };
    case "voice":
      return { type: "voice", data: parseVoiceEvent(value) };
    case "note":
      return { type: "note", data: parseNote(value) };
    case "schedules":
      return { type: "schedules", data: parseSchedulesEvent(value) };
    case "show":
      return { type: "show", data: parseShowEvent(value) };
    default:
      if (name.startsWith("room.")) return parseRoomEvent(name, value);
      // The agent events (tree, full_auto, throttled_mode, daemon, delta, streaming, approval, approval_resolved),
      // then the question events (question, question_resolved).
      return parseAgentEvent(name, value) ?? parseQuestionEvent(name, value);
  }
}

/** Checks a `{id}` reply from POST /api/agent/send or /api/action. */
export function parseIdReply(value: unknown): { id: string } {
  return { id: requireId(value, "reply").id };
}

/** Checks a `{token}` reply from POST /api/login. */
export function parseToken(value: unknown): string {
  if (!isDict(value) || typeof value.token !== "string" || !value.token)
    throw new Error("login: missing token");
  return value.token;
}

/**
 * Checks a GET /api/health body, `{rows: [...]}`. A row without a string id is
 * dropped; an unknown level reads as `attention` (never a quiet ok), and a null
 * `fix` or `command` as "".
 */
export function parseConsoleHealth(value: unknown): ConsoleCheck[] {
  const rows = isDict(value) ? dictList(value.rows) : [];
  return rows
    .filter((row): row is Dict & { id: string } => typeof row.id === "string")
    .map((row) => ({
      id: row.id,
      name: stringOr(row.name, row.id),
      level: CHECK_LEVELS.find((level) => level === row.level) ?? "attention",
      state: stringOr(row.state, ""),
      words: stringOr(row.words, ""),
      fix: stringOr(row.fix, ""),
      command: stringOr(row.command, ""),
    }));
}
