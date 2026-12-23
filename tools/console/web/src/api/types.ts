// Wire types for the console backend (tools/console/src). Everything the
// server sends is untrusted until api/parse.ts has checked its shape. The
// agent events' types are in agents/types.ts.
import type { ModelSettings } from "./models/types";
import type { AgentEvent, Appearance } from "./agents/types";
import type { QuestionEvent } from "./questions/types";
import type { RoomEvent } from "./rooms/types";
import type { UsageWindowName } from "./ui/prefs";

/** `starting`: the hub process is up but not listening yet (loading its models). */
export type VoicePhase = "starting" | "listening" | "thinking" | "speaking" | "off";

export interface VoiceState {
  running: boolean;
  phase: VoicePhase | null;
  startedBy: string | null;
}

export interface BoardSave {
  name: string;
  updatedAt: string | number | null;
  /** One line about what is on the board; null until the backend passes it through. */
  description: string | null;
  /** What can redraw it from live data (`tasks` or `todo`); null means no `Show live version`. */
  refresher: string | null;
}

export interface BoardState {
  saves: BoardSave[];
  /**
   * The whiteboard's view: `"items"` (drawn or loaded items), `"todo"`, `"idle"` or `"night"`;
   * null when it is off or an older build reports none.
   */
  view: string | null;
  /**
   * How many items the whiteboard holds (its status's `item_count`); null when it is off or
   * an older build sends none. Zero means an `items` view is empty, so a load wipes nothing.
   */
  itemCount: number | null;
  /** The whiteboard daemon answered. False until the first board request starts it. */
  online: boolean;
  /** How many projector pages are connected; null when it is off or sends none. */
  pagesConnected: number | null;
  /** The camera in words (`1920x1080 via msmf`); null when unknown. */
  camera: string | null;
  /** Whether the camera is calibrated; null when unknown. */
  calibrated: boolean | null;
  /** Whether the board is fitted to the projector; null when unknown. */
  fitted: boolean | null;
  /** The board's size in board pixels; null when unknown. */
  stage: { width: number; height: number } | null;
  /** Words when the daemon answered but not with its status; null otherwise. */
  error: string | null;
}

/** A model and effort; null means not set. */
export interface ModelPick {
  model: string | null;
  effort: string | null;
}

/** The lists a pick's index points into; null is "use my user settings". */
export interface ModelChoices {
  model: (string | null)[];
  effort: (string | null)[];
}

export type ModelTarget = "orchestrator" | "agents";
export type ModelField = keyof ModelChoices | "ceiling";

/** The model ceiling, "Highest model agents may use"; `unreadable` when its file is bad (agents cap at sonnet). */
export interface CeilingState {
  ceiling: string | null;
  unreadable: boolean;
}

export interface ModelsState {
  orchestrator: {
    /** settings.local.json's pick for new Signal sessions; null when the file can't be read. */
    next: ModelPick | null;
  };
  /** Null from a server that predates the ceiling. */
  agents: CeilingState | null;
  /** Settings > Models' picks; null from an older server. */
  settings: ModelSettings | null;
  choices: {
    orchestrator: ModelChoices;
    /** The ceiling list a pick indexes into (null first: no limit); null from an older server. */
    agents: { ceiling: (string | null)[] } | null;
  };
}

export interface ServerState {
  voice: VoiceState;
  board: BoardState;
  /** Null from an older server. */
  models: ModelsState | null;
  /** The owner's away mode, for the title row; null while unreadable or from an older server. */
  away: AwayInfo | null;
  /**
   * The full `console open` command line, with the server's own absolute project path, so it
   * runs from any folder. Cached for while the server is down; null from an older server.
   */
  openCommand: string | null;
  /** The PC page's saved look, so it follows a change made elsewhere; null on the phone. */
  appearance: Appearance | null;
}

/** `console` is the UI's own `note` rows; the server never sends it as a message role. */
export type MessageRole = "you" | "claude" | "console";
export type MessageKind = "chat" | "action" | "note";

export interface Message {
  id: string;
  role: MessageRole;
  text: string;
  at: string | number;
  kind: MessageKind;
  /** The agent a reply came from (or a send went to); none for main on an older server. */
  agent?: string;
  /** The reply was cut off (an error or Stop & send) and shows `(interrupted)`. */
  interrupted?: boolean;
  /** A reply's `agent|messageId|part`: the streamed text it replaces (agents' streamKeyOf). */
  streamKey?: string;
}

/** A console notice, e.g. main restarted; shown in the chat stream. */
export interface Note {
  id: string;
  text: string;
  at: string | number;
  /** The agent it is about (main restarted, a compaction, a usage warning); none for the console's own. */
  agent?: string;
}

/**
 * `sent`: a typed message reached the agent now; `queued`: the agent was busy, so it waits for the running turn (a
 * `failed` can still follow it); a button's action goes `running`, then `done` or `failed`.
 */
export type DeliveryStatus = "sent" | "queued" | "running" | "done" | "failed";

export interface Delivery {
  /** The delivery event's own id (replayed events repeat it). */
  id: string;
  /** The message this delivery is about. */
  messageId: string;
  status: DeliveryStatus;
  error?: string;
  /** What a `done` action did, in words. */
  result?: string;
}

export type VoiceEventKind = "heard" | "said" | "note";

export interface VoiceEvent {
  id: string;
  kind: VoiceEventKind;
  text: string;
  at: string | number;
}

/** One task in the Tasks page, from tasks.json via the `tasks` event. */
export type TaskStatus = "review" | "building" | "needs_you" | "queued" | "done";

export interface TaskInfo {
  id: string;
  name: string;
  pct: number;
  status: TaskStatus;
  /** The board's status number: 1 review, 2 building, 3 needs you, 4 queued, 5 done. */
  number: number;
  next: string;
  /** What the owner must do; set on `needs_you` tasks. */
  you: string;
  updatedAt: string;
}

export interface UsageWindow {
  usedPct: number;
  resetsAt: string;
}

export interface UsageInfo {
  /** Null when unknown or already reset. */
  fiveHour: UsageWindow | null;
  sevenDay: UsageWindow | null;
  agents: number;
  /** The usage file's last write; null when it has none. */
  updatedAt: string | null;
  /** The newest stored window, even an expired one; null with none. Words "no reading since". */
  lastReading: LastReading | null;
}

/** The usage file's newest window reading: which window, when, and who wrote it. */
export interface LastReading {
  window: UsageWindowName;
  usedPct: number;
  at: string | null;
  source: string;
}

/** The `tasks` event: tasks in display order plus the usage line. */
export interface TasksPayload {
  updatedAt: string | null;
  /** review, building and needs_you, most finished first. */
  active: TaskInfo[];
  queued: TaskInfo[];
  /** Newest first. */
  done: TaskInfo[];
  needsYou: number;
  overallPct: number | null;
  /** Null while usage.json has never been read. */
  usage: UsageInfo | null;
}

export type DeviceState = "on" | "off" | "unknown";

/** One device row (Settings' DEVICES group); `words` always says the state. */
export interface DeviceRow {
  id: string;
  name: string;
  state: DeviceState;
  words: string;
  /** Only the webcam: its live stream can be shown. */
  canOpen: boolean;
}

export type AwayState = "here" | "away" | "asleep";

export interface AwayInfo {
  state: AwayState;
  /** When away mode ends (ISO); null while here. */
  endsAt: string | null;
  note: string;
}

/** GET /api/devices. `away` is null when the brief's state can't be read. */
export interface DevicesPayload {
  devices: DeviceRow[];
  away: AwayInfo | null;
}

/** ok: nothing to do; attention: works, but needs a look; fail: the console can't work. */
export type CheckLevel = "ok" | "attention" | "fail";

/** One of the console's own checks (GET /api/health), as `console doctor` prints it. */
export interface ConsoleCheck {
  /** Stable, e.g. `web-build`; never a socket name or token. */
  id: string;
  name: string;
  level: CheckLevel;
  /** The state in a word or two: `running`, `missing`, `taken`. */
  state: string;
  /** One sentence on what was found. */
  words: string;
  /** What to do, in one sentence; "" when the row is ok. */
  fix: string;
  /** A command that fixes it, runnable as shown; "" when there is none. */
  command: string;
}

/** One parsed SSE event from GET /api/events. */
export type ServerEvent =
  | { type: "state"; data: ServerState }
  | { type: "tasks"; data: TasksPayload }
  | { type: "message"; data: Message }
  | { type: "delivery"; data: Delivery }
  | { type: "voice"; data: VoiceEvent }
  | { type: "note"; data: Note }
  /** A schedule changed (a console write): the Scheduler and that tool's page re-read at once. */
  | { type: "schedules"; data: { id: string; tool: string } }
  /** A desktop shell brought this window forward for an agent's chat (null: Main's). */
  | { type: "show"; data: { id: string; agent: string | null } }
  | AgentEvent
  | QuestionEvent
  | RoomEvent;

export type ActionName =
  | "voice.start"
  | "voice.stop"
  | "board.load"
  | "board.todo"
  | "board.idle"
  | "board.realign"
  | "board.calibrate"
  | "board.outline"
  | "board.fit"
  | "board.update"
  | "board.stop"
  | "sleep.on"
  | "sleep.off";

export interface ActionArgs {
  name?: string;
  /** `sleep.on`: when to wake (`07:00`, `7am` or an ISO date-time); left out for no wake time. */
  wakeAt?: string;
}
