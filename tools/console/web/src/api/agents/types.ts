// Wire types for the agent events and routes (spec 7.1-7.4, 7.16): the
// sessions daemon's agent tree, whether the daemon answers, streamed reply text,
// approvals, full auto, throttled mode and the saved look. The event shapes are the console bridge's
// (tools/console/src/signal_console/agents/bridge/README.md); tree nodes keep
// the daemon's snake_case on the wire and are turned camelCase in parse.ts.
import type { RoomMark } from "./mark";

/** A daemon agent's state (`daemon/session/record.py` SessionState); anything else reads `unknown`. */
export type AgentState =
  "idle" | "working" | "awaiting_permission" | "asking" | "stopped" | "error" | "unknown";

/** `main` is the orchestrator; an adopted session counts as a manager; a helper is one's
 *  builder or reviewer. */
export type AgentRole = "main" | "manager" | "adopted" | "helper";

/** A read-only subagent under an agent; its messages arrive whole, step by step. */
export interface SubagentNode {
  id: string;
  kind: string;
  description: string;
  /** `running`, `done`, `failed` or `stopped`, as the daemon words it. */
  state: string;
  /** The live progress line; "" when none. */
  progress: string;
  /** The name the call gave (`sonnet`); null when it named none, or it isn't known. */
  model: string | null;
  /** The model in words, "model not named" included; null when it isn't known. */
  modelLabel: string | null;
}

/** The daemon's roll-up for a manager: `inactive` means it is idle with nothing running or about to fire. */
export type Activity = "active" | "inactive";

/** A move to another source's model that runs, or that didn't work. */
export interface ModelSwitch {
  toLabel: string;
  state: "writing_notes" | "starting" | "returning" | "failed" | "called_off";
  /** The whole line to show, in the daemon's words. */
  text: string;
}

/** One agent in the tree (the daemon's `agent_node`, local paths already dropped). */
export interface AgentNode {
  id: string;
  role: AgentRole;
  name: string;
  state: AgentState;
  isLive: boolean;
  model: string | null;
  /** Where the model runs (`claude`, `local`); null from an older daemon. */
  source: string | null;
  /** The model in words, as the daemon says it; null from an older daemon. */
  modelLabel: string | null;
  /** Why it runs on this model, in a sentence; null when none was kept. */
  modelWhy: string | null;
  /** The id of the named manager's setup it came from; null for any other agent. */
  named: string | null;
  /** Why it was moved off a local model, or null. */
  movedWhy?: string | null;
  /** Null when no switch of source runs or failed since the owner's last message. */
  modelSwitch: ModelSwitch | null;
  /** A private job: a local model only, and nothing of it leaves the PC. Absent otherwise. */
  isPrivate?: boolean;
  /** Why a private job hasn't started yet; absent when it isn't waiting. */
  waitingFor?: string | null;
  costUsd: number;
  ctxPct: number | null;
  /** The task's percent its agent last reported (report_progress); null when none. */
  progressPct: number | null;
  /** What it is working on; "" when none. */
  task: string;
  branch: string | null;
  /** The last error, for the `error` state; "" when none. */
  error: string;
  /** Prompts waiting for the running turn to end. */
  queuedCount: number;
  /** Throttled mode holds its next turn until another agent's ends. */
  waitsTurn: boolean;
  /** Active or inactive; null for main, which is never rolled up. */
  activity: Activity | null;
  /** When it went inactive, in the daemon's local time `YYYY-MM-DD HH:MM:SS`; null while active. */
  idleSince: string | null;
  /** Pinned to the top group of Home's tree. */
  pinned: boolean;
  /** Messages from this agent the owner hasn't seen yet. */
  unread: number;
  /** Whether it has been given text from a room; only `unmarked` means it hasn't. */
  mark: RoomMark;
  /** When it raised "needs you", exactly as sent; "" when set but unreadable; null when not set. */
  needsOwnerAt: string | null;
  subagents: SubagentNode[];
}

/** The `tree` event: main (null when it doesn't exist) and its managers in the daemon's order. */
export interface AgentTree {
  main: AgentNode | null;
  managers: AgentNode[];
}

/** Throttled mode: fewer agents at once while it is on. */
export interface ThrottledMode {
  on: boolean;
  /** How many may work at once while it is on. */
  agents: number;
}

/** What to change of it. */
export type ThrottledChange = Partial<ThrottledMode>;

/** Which streamed part a `delta` or `streaming` event is about. */
export interface StreamRef {
  agent: string;
  messageId: string;
  part: string;
}

/** `delta`: text to append to a part. `streaming`: the part's whole text so far. */
export interface StreamText extends StreamRef {
  text: string;
}

/** A tool call waiting for Allow or Deny (spec 7.4). */
export interface Approval {
  /** What POST /api/approve takes. */
  id: string;
  agent: string;
  tool: string;
  description: string;
  repo: string;
  at: string | number;
}

/** The answer to an approval: by the owner, a timeout, or a cancel. */
export interface ApprovalResolved {
  approvalId: string;
  allow: boolean;
  outcome: string;
}

/** The saved look (GET/POST /api/settings/appearance, plan D14). */
export interface Appearance {
  theme: string;
  highContrast: boolean;
}

/** `live` switches the running conversation; `restart` starts again from notes. */
export type SwitchHow = "live" | "restart";

/** One model in the menu, with the daemon's reason when it can't be picked. */
export interface ModelOption {
  ref: string;
  label: string;
  /** 1 is the strongest; null when it has no tier. */
  tier: number | null;
  how: SwitchHow;
  isCurrent: boolean;
  refused: string | null;
  /** A fact about it, such as that it isn't loaded yet. */
  note: string | null;
}

/** One source's models in the menu. */
export interface ModelGroup {
  source: string;
  title: string;
  how: SwitchHow;
  /** Why the whole group is off. */
  refused: string | null;
  options: ModelOption[];
}

/** GET /api/agent/models: what one agent could switch to. */
export interface ModelMenu {
  /** Claude's usage in words; null when there is nothing to say. */
  usage: string | null;
  /** Why this agent's model can't change at all. */
  refused: string | null;
  groups: ModelGroup[];
}

/** `queue` waits for the running turn; `stop` cuts it and sends at once (Stop & send). */
export type SendMode = "queue" | "stop";

/** The agent events, as ServerEvent members. */
export type AgentEvent =
  | { type: "tree"; data: AgentTree }
  | { type: "full_auto"; data: { on: boolean } }
  /** Null: the daemon is too old to know the mode. */
  | { type: "throttled_mode"; data: ThrottledMode | null }
  | { type: "daemon"; data: { up: boolean } }
  | { type: "delta"; data: StreamText }
  | { type: "streaming"; data: StreamText }
  | { type: "approval"; data: Approval }
  | { type: "approval_resolved"; data: ApprovalResolved };
