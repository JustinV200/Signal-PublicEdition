// Shape checks for the agent events and the appearance reply. Like the rest
// of api, nothing from the server reaches the store unchecked: a malformed
// node or field falls back to a safe value, and an event without the fields
// it is keyed on throws (events.ts logs it and drops just that event).
import { dictList, isDict, isTime, numberOrNull, stringOr } from "../parseFields";
import type { Dict } from "../parseFields";
import { parseNeedsOwnerAt, parseRoomMark } from "./mark";
import type {
  Activity,
  AgentEvent,
  AgentNode,
  AgentRole,
  AgentState,
  AgentTree,
  Appearance,
  Approval,
  ApprovalResolved,
  ModelGroup,
  ModelMenu,
  ModelSwitch,
  ModelOption,
  StreamText,
  SubagentNode,
  ThrottledMode,
} from "./types";

const AGENT_STATES: readonly AgentState[] = [
  "idle",
  "working",
  "awaiting_permission",
  "asking",
  "stopped",
  "error",
];
const AGENT_ROLES: readonly AgentRole[] = ["main", "manager", "adopted", "helper"];
const ACTIVITIES: readonly Activity[] = ["active", "inactive"];

/** The unread count: a non-negative whole number, else 0. */
function unreadCount(value: unknown): number {
  const count = numberOrNull(value);
  return count !== null && Number.isInteger(count) && count > 0 ? count : 0;
}

/** A required string field; throws naming the event when it is missing. */
function requireString(dict: Dict, key: string, what: string): string {
  const value = dict[key];
  if (typeof value !== "string" || !value) throw new Error(`${what}: missing ${key}`);
  return value;
}

/** A part number or name as a string (the bridge sends a number). */
function partOf(value: unknown): string {
  return typeof value === "number" || typeof value === "string" ? String(value) : "0";
}

function parseSubagent(dict: Dict): SubagentNode {
  return {
    id: stringOr(dict.id, ""),
    kind: stringOr(dict.kind, "subagent"),
    description: stringOr(dict.description, ""),
    state: stringOr(dict.state, "running"),
    progress: stringOr(dict.progress, ""),
    model: stringOr(dict.model, null),
    modelLabel: stringOr(dict.model_label, null),
  };
}

const SWITCH_STATES: readonly ModelSwitch["state"][] = [
  "writing_notes",
  "starting",
  "returning",
  "failed",
  "called_off",
];

/** A node's `model_switch`; null when absent (an older daemon) or not understood. */
function parseModelSwitch(value: unknown): ModelSwitch | null {
  if (!isDict(value)) return null;
  const state = SWITCH_STATES.find((known) => known === value.state);
  const text = stringOr(value.text, "");
  return state && text ? { toLabel: stringOr(value.to_label, ""), state, text } : null;
}

/** One tree node; null when it has no id (it can't be shown or targeted). */
function parseNode(value: unknown): AgentNode | null {
  if (!isDict(value) || typeof value.id !== "string" || !value.id) return null;
  return {
    id: value.id,
    role: AGENT_ROLES.find((role) => role === value.role) ?? "manager",
    name: stringOr(value.name, "") || value.id,
    state: AGENT_STATES.find((state) => state === value.state) ?? "unknown",
    isLive: value.is_live === true,
    model: stringOr(value.model, null),
    source: stringOr(value.source, null),
    modelLabel: stringOr(value.model_label, null),
    modelWhy: stringOr(value.model_why, null),
    named: stringOr(value.named, null),
    movedWhy: stringOr(value.moved_why, null),
    modelSwitch: parseModelSwitch(value.model_switch),
    ...(value.is_private === true && {
      isPrivate: true,
      waitingFor: stringOr(value.waiting_for, null),
    }),
    costUsd: numberOrNull(value.cost_usd) ?? 0,
    ctxPct: numberOrNull(value.ctx_pct),
    progressPct: numberOrNull(value.progress_pct),
    task: stringOr(value.current_task, ""),
    branch: stringOr(value.branch, null),
    error: stringOr(value.error, ""),
    queuedCount: numberOrNull(value.queued_count) ?? 0,
    waitsTurn: value.waits_turn === true,
    activity: ACTIVITIES.find((activity) => activity === value.activity) ?? null,
    idleSince: stringOr(value.idle_since, null),
    pinned: value.pinned === true,
    unread: unreadCount(value.unread),
    mark: parseRoomMark(value),
    needsOwnerAt: parseNeedsOwnerAt(value),
    subagents: dictList(value.subagents)
      .map(parseSubagent)
      .filter((sub) => sub.id),
  };
}

/** The `tree` event's `{tree: {main, managers}}`. */
export function parseTree(value: unknown): AgentTree {
  const tree = isDict(value) && isDict(value.tree) ? value.tree : {};
  const managers = Array.isArray(tree.managers) ? tree.managers : [];
  return {
    main: parseNode(tree.main),
    managers: managers.map(parseNode).filter((node): node is AgentNode => node !== null),
  };
}

function parseOption(dict: Dict): ModelOption {
  return {
    ref: stringOr(dict.ref, ""),
    label: stringOr(dict.label, "") || stringOr(dict.ref, ""),
    tier: numberOrNull(dict.tier),
    how: dict.how === "restart" ? "restart" : "live",
    isCurrent: dict.is_current === true,
    refused: stringOr(dict.refused, null),
    note: stringOr(dict.note, null),
  };
}

function parseGroup(dict: Dict): ModelGroup {
  return {
    source: stringOr(dict.source, ""),
    title: stringOr(dict.title, "") || stringOr(dict.source, ""),
    how: dict.how === "restart" ? "restart" : "live",
    refused: stringOr(dict.refused, null),
    options: dictList(dict.options)
      .map(parseOption)
      .filter((option) => option.ref),
  };
}

/** GET /api/agent/models. Throws on a reply without groups. */
export function parseModelMenu(value: unknown): ModelMenu {
  if (!isDict(value) || !Array.isArray(value.groups)) throw new Error("the model list was empty");
  return {
    usage: stringOr(value.usage, null),
    refused: stringOr(value.refused, null),
    groups: dictList(value.groups).map(parseGroup),
  };
}

/** A `delta` or `streaming` event: which part, and its text. */
function parseStreamText(value: unknown, what: string): StreamText {
  if (!isDict(value)) throw new Error(`${what}: not an object`);
  return {
    agent: requireString(value, "agent", what),
    messageId: requireString(value, "messageId", what),
    part: partOf(value.part),
    text: stringOr(value.text, ""),
  };
}

function parseApproval(value: unknown): Approval {
  if (!isDict(value)) throw new Error("approval: not an object");
  return {
    id: requireString(value, "id", "approval"),
    agent: stringOr(value.agent, ""),
    tool: stringOr(value.tool, ""),
    description: stringOr(value.description, ""),
    repo: stringOr(value.repo, ""),
    at: isTime(value.at) ? value.at : Date.now(),
  };
}

function parseApprovalResolved(value: unknown): ApprovalResolved {
  if (!isDict(value)) throw new Error("approval_resolved: not an object");
  return {
    approvalId: requireString(value, "approvalId", "approval_resolved"),
    allow: value.allow === true,
    outcome: stringOr(value.outcome, "answered"),
  };
}

/** Throttled mode from its event or its route's reply; null when the daemon doesn't know it. */
export function parseThrottledMode(value: unknown): ThrottledMode | null {
  if (!isDict(value) || typeof value.on !== "boolean") return null;
  const agents = numberOrNull(value.agents);
  return agents === null ? null : { on: value.on, agents };
}

/** Parses one agent event by name; null for a name that isn't one. */
export function parseAgentEvent(name: string, value: unknown): AgentEvent | null {
  switch (name) {
    case "tree":
      return { type: "tree", data: parseTree(value) };
    case "full_auto":
      return { type: "full_auto", data: { on: isDict(value) && value.on === true } };
    case "throttled_mode":
      return { type: "throttled_mode", data: parseThrottledMode(value) };
    case "daemon":
      // A malformed one reads as down, which only shows a sentence.
      return { type: "daemon", data: { up: isDict(value) && value.up === true } };
    case "delta":
    case "streaming":
      return { type: name, data: parseStreamText(value, name) };
    case "approval":
      return { type: "approval", data: parseApproval(value) };
    case "approval_resolved":
      return { type: "approval_resolved", data: parseApprovalResolved(value) };
    default:
      return null;
  }
}

/** The stream key a message or streamed part is matched on: agent, message id and part. */
export function streamKeyOf(ref: { agent: string; messageId: string; part: string }): string {
  return `${ref.agent}|${ref.messageId}|${ref.part}`;
}

/** The message fields only agent replies carry: who, whether it was cut off, its stream key. */
export function parseReplyFields(dict: Dict): {
  agent?: string;
  interrupted?: boolean;
  streamKey?: string;
} {
  const agent = stringOr(dict.agent, "") || undefined;
  const messageId = stringOr(dict.messageId, "");
  return {
    agent,
    interrupted: dict.interrupted === true || undefined,
    streamKey:
      agent && messageId ? streamKeyOf({ agent, messageId, part: partOf(dict.part) }) : undefined,
  };
}

/**
 * GET /api/settings/appearance. Throws on a bad shape, so the caller falls back to the default.
 */
export function parseAppearance(value: unknown): Appearance {
  if (!isDict(value) || typeof value.theme !== "string" || typeof value.highContrast !== "boolean")
    throw new Error("appearance: bad shape");
  return { theme: value.theme, highContrast: value.highContrast };
}
