// The Scheduler page's data, as the console's provider serves it (`GET /api/tools/scheduler/
// page?parts=view`) after `parse.ts` has checked it. Time words, action words and agent names
// are made by the page from these (the server has no clock words and no agent names).
import type { RunLink, RunResult } from "../../../../api/scheduler";

export type { RunLink, RunResult };
export type SourceKind = "scheduler" | "agent" | "tool" | "setup";
export type RowState =
  "scheduled" | "watching" | "paused" | "blocked" | "ended" | "missing" | "on" | "notRunning";

/** A row's newest run. */
export interface LastRun {
  at: string;
  result: RunResult | null;
  reason: string;
  link: RunLink | null;
}

/** A stored item as `scheduler list` prints it; trigger, action, conditions and limits stay raw (sent back on Edit). */
export interface SchedulerItem {
  id: string;
  name: string;
  owner: string;
  createdBy: string;
  paused: boolean;
  trigger: Record<string, unknown>;
  action: Record<string, unknown>;
  conditions: Record<string, unknown>;
  limits: Record<string, unknown>;
  cooldownMinutes: number;
}

/** A tool or setup row's time, as the server sends it (null for scheduler and wait rows: their form reads `item.trigger`). */
export type RowWhen =
  | { kind: "time_of_day"; value: string; tz: string | null }
  | { kind: "datetime"; value: string; tz: string | null }
  | { kind: "daily"; times: string[] }
  | { kind: "interval"; minutes: number }
  | { kind: "logon" }
  | { kind: "other" };

/** One option of a tool's action that the form can change. */
export interface ToolOption {
  name: string;
  label: string;
  type: "bool" | "int" | "choice" | "text";
  value: boolean | number | string;
  min?: number;
  max?: number;
  choices?: string[];
  maxChars?: number;
}

/** The words for why each verb is off (null when it's on or has nothing to say). */
export interface WhyNot {
  pause: string | null;
  run: string | null;
  remove: string | null;
  edit: string | null;
}

/** One line of the list. */
export interface ScheduleRow {
  kind: "row";
  key: string;
  source: SourceKind;
  sourceLabel: string;
  id: string;
  itemId: string | null;
  agent: string | null;
  tool: string | null;
  /** The tool's display name (setup rows); "" when unknown. */
  toolName: string;
  name: string;
  triggerWords: string;
  checkedWords: string | null;
  nextRun: string | null;
  since: string | null;
  lastRun: LastRun | null;
  state: RowState;
  endedWords: string | null;
  canPause: boolean;
  canRunNow: boolean;
  isLogon: boolean;
  /** Delete (scheduler), Cancel (wait), Remove (tool, setup). */
  canRemove: boolean;
  canEdit: boolean;
  /** A missing setup task that can be set up again. */
  canRestore: boolean;
  isProtected: boolean;
  whyNot: WhyNot;
  when: RowWhen | null;
  options: ToolOption[];
  /** What Remove would stop, for its confirm; null for none. */
  removeImpact: string | null;
  /** Words when the tool or setup found its OS task's time differs from its own data; else null. */
  changedOutside: string | null;
  item: SchedulerItem | null;
}

/** The one line a source that couldn't be read shows. */
export interface ErrorRow {
  kind: "error";
  key: string;
  source: SourceKind;
  sourceLabel: string;
  error: string;
}

export type ListRow = ScheduleRow | ErrorRow;

/** `scheduler check`: ok is the daemon running with writes on. */
export interface SchedulerCheck {
  ok: boolean;
  words: string;
  fix: string;
  command: string;
}

export type ApprovalState = "approved" | "notApproved" | "changed" | "unknown";

/** The scheduler's caps, from its config. */
export interface Caps {
  globalRunsPerHour: number;
  minIntervalMinutes: number;
  catchupHours: number;
  fiveHourPct: number;
  weeklyPct: number;
}

/** Everything the list needs. */
export interface SchedulerView {
  rows: ListRow[];
  check: SchedulerCheck;
  approval: { state: ApprovalState; approvedAt: string | null; error: string };
  commands: Readonly<Record<string, readonly string[]>>;
  caps: Caps;
  platform: "windows" | "linux";
  failedSources: string[];
}
