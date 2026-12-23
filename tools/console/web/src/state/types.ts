// The state package's types: the store's state (AppState), the actions it
// takes (StoreAction) and the pieces they are made of. reducer.ts holds the
// values and the transitions.
import type {
  ActionArgs,
  ActionName,
  ConsoleCheck,
  DeliveryStatus,
  Message,
  ServerEvent,
  ServerState,
  TasksPayload,
  ToolHealth,
  ToolSwitchRow,
  UiPrefs,
  UpdatesPayload,
  VoiceEvent,
} from "../api";
import type { AgentsState } from "./agents";
import type { QuestionAction, QuestionsState } from "./questions";

/**
 * The open view: Home, a tool's page for `tool` (`toolPage` names it), and Settings for
 * `system` and `setup` (the setup wizard, a Settings page of its own).
 */
export type View = "home" | "tool" | "system" | "setup";
export type Auth = "checking" | "in" | "out";

/** `since`: epoch ms the server stopped answering (kept across retries until it answers). */
export type Connection =
  | { status: "connecting" }
  | { status: "online" }
  | { status: "offline"; retryAt: number; since: number };

/**
 * What a local message asked the server to do; `[retry]` re-sends it. A text names its
 * agent (null: main) and whether it was a Stop & send.
 */
export type Origin =
  | { kind: "text"; text: string; agent: string | null; stop: boolean }
  | { kind: "action"; action: ActionName; args?: ActionArgs };

/** `sending` is local (the POST is out); the rest come from `delivery` events. */
export type LocalDelivery = "sending" | DeliveryStatus;

export interface LocalMessage extends Message {
  delivery?: LocalDelivery;
  error?: string;
  /** What a finished action did, in words (from its `done` delivery). */
  result?: string;
  /** Epoch ms the page first heard this row's `done` or `failed`; the result strip's done clears 30 s after it. */
  settledAt?: number;
  origin?: Origin;
  /** The temp id a local send started with; rows key on it so the id swap keeps the DOM node. */
  localId?: string;
}

/** The console's own checks (GET /api/health) as last read; useConsoleHealth fills it. */
export interface ConsoleHealth {
  /** The rows; null before the first good read. */
  checks: ConsoleCheck[] | null;
  /** Why the last read failed; null when it worked. */
  error: string | null;
  loading: boolean;
}

export interface AppState {
  auth: Auth;
  /** Why the page is signed out, in the server's words; null when it never said (or signed in). */
  signOutReason: string | null;
  /** The server's `console open` command line, from the last state or 401; null before either. */
  openCommand: string | null;
  connection: Connection;
  server: ServerState | null;
  /** The orchestrator's task list from the `tasks` event; null until the first one. */
  tasks: TasksPayload | null;
  /** Epoch ms the page first saw main working (the daemon's tree); null unless `working`. */
  busySince: number | null;
  messages: LocalMessage[];
  /**
   * How many reply and note rows (`isNewsRow`) the owner has seen: set to all of them while
   * Chat is open at the bottom, and bumped for each replayed one stamped before `openedAt`.
   * `chatNewCount` is the rest.
   */
  chatSeenCount: number;
  /** Epoch ms of the page's first server event (before any replay); null until it. */
  openedAt: number | null;
  voiceFeed: VoiceEvent[];
  view: View;
  /** Key (`boardRowKey`) of the `▸` row in the Whiteboard page's saves list; the idle row when that board is gone. */
  boardKey: string;
  /** The help panel is open above the view. */
  helpOpen: boolean;
  /** Epoch ms the server last sent anything (an event or a keepalive); null before the first. */
  syncedAt: number | null;
  /** Bumped by the Refresh button; the stream and Settings' devices poll re-read when it moves. */
  refreshTick: number;
  /** The console's health checks: read at sign-in, on opening Settings and on Refresh. */
  health: ConsoleHealth;
  /** Bumped by Settings' Check again; useConsoleHealth re-reads when it moves. */
  healthTick: number;
  /** The last GET /api/updates; null before the first read and in a copy without the update route (no update surface shows). */
  updates: UpdatesPayload | null;
  /** Bumped after a check, update or undo; useUpdates re-reads when it moves. */
  updatesTick: number;
  /** The tool the setup wizard should open at (a Settings tools row's button or `#t=`); null: resume. */
  setupTool: string | null;
  /** The failing check a Fix button opened Setup for; its tool page leads with it. Cleared on leaving Setup. */
  setupCheck: ToolHealth | null;
  /** The wizard's page (wizardScreens' screenKey, e.g. `tool:mail`), kept across view switches; null: resume. */
  setupPage: string | null;
  /** What the owner typed in the wizard's fields, by field key, kept across view switches. */
  setupDrafts: Readonly<Record<string, string>>;
  /** The console tour's stop while it runs (its last stop while an off-tour tab is open), else null. */
  tourStop: View | null;
  /** The agent tree, full auto, streamed replies, approvals and the composer's target. */
  agents: AgentsState;
  /** The questions agents asked the owner that still wait, and whether the dialog is hidden. */
  questions: QuestionsState;
  /** The tool whose page the `tool` view shows (kept after leaving it); null before one opened. */
  toolPage: string | null;
  /** The last GET /api/tools/switches rows (the new shell's tabs and usage); null before the first read. */
  toolSwitches: readonly ToolSwitchRow[] | null;
  /** The saved UI choices (the header's usage windows); null until read. */
  uiPrefs: UiPrefs | null;
  /** The last `schedules` event: which tool, and a count so a repeat still reads as new; null before one. */
  schedulesChanged: { tool: string; seq: number } | null;
  /** Counts the shell's `show` events, so Home closes an open subagent transcript for each. */
  showTick: number;
}

export type StoreAction =
  | { type: "auth"; auth: Auth; reason?: string; openCommand?: string | null }
  | { type: "connection"; connection: Connection }
  | { type: "server"; event: ServerEvent; now: number }
  | { type: "sendStarted"; message: LocalMessage }
  | { type: "sendAccepted"; tempId: string; id: string }
  | { type: "sendFailed"; tempId: string; error: string }
  | { type: "view"; view: View }
  /** Chat is open and scrolled to the bottom: every row so far is seen. */
  | { type: "chatSeen" }
  | { type: "boardSelect"; key: string }
  | { type: "boardCursorMove"; delta: number }
  | { type: "help"; open: boolean }
  | { type: "alive"; at: number }
  | { type: "refresh" }
  | { type: "health"; health: ConsoleHealth }
  | { type: "recheckHealth" }
  | { type: "updates"; updates: UpdatesPayload | null }
  | { type: "recheckUpdates" }
  /** Opens the setup wizard at `tool` (null: resume), with the failing `check` a Fix button came from. */
  | { type: "openSetup"; tool: string | null; check?: ToolHealth }
  | { type: "setupPage"; page: string }
  /** `text` null forgets the draft (the saved value shows again). */
  | { type: "setupDraft"; key: string; text: string | null }
  | { type: "tour"; stop: View | null }
  /** The composer sends to, and the chat shows, this agent (null: main). */
  | { type: "target"; agent: string | null }
  /** Opens `tool`'s page (the new shell's `tool` view). */
  | { type: "openTool"; tool: string }
  | { type: "toolSwitches"; rows: readonly ToolSwitchRow[] }
  | { type: "uiPrefs"; prefs: UiPrefs }
  | QuestionAction;
