// Wire types for a tool's page (GET /api/tools/<tool>/page and its sibling
// routes): the parts the frame reads, in camelCase. Each part either holds its
// data or says in words why it couldn't be read, so one failing process blanks
// one part and not the page. The server (console server/tool_pages) is the
// source of truth; these only mirror what it prints.
import type { SettingRow, ToolHealth } from "../setup";

/** Why a part couldn't be read; `fix` and `command` are "" when the server gave none. */
export interface PartError {
  error: string;
  fix: string;
  command: string;
  /** A rooms part's RoomsErrorCode, e.g. "not_built"; absent for every other failure. */
  code?: string;
}

/** One part of a page read: its data, or why there is none. */
export type PagePart<T> = { ok: true; data: T } | { ok: false; error: PartError };

/** The names `?parts=` takes. */
export type PagePartName = "status" | "settings" | "activity" | "view" | "advanced";

/** When a scheduled task runs (`setup autostart`'s `when`). */
export interface AutostartWhen {
  /** `logon`, `daily`, `interval` or `other`. */
  kind: string;
  /** A daily task's start times (`07:00`); empty for other kinds. */
  times: string[];
  /** An interval task's minutes; null for other kinds. */
  minutes: number | null;
}

/** The tool's scheduled task (`setup autostart`). */
export interface AutostartFacts {
  /** The task's own name (`Signal mail digest`). */
  name: string;
  state: "on" | "off" | "missing";
  running: boolean;
  nextRun: string | null;
  lastRun: string | null;
  lastResult: string | null;
  /** When it runs; null when setup couldn't say (a missing task). */
  when: AutostartWhen | null;
}

/** The `status` part. */
export interface StatusData {
  /** This tool's `setup status --json` row; null when setup doesn't list it. */
  row: ToolHealth | null;
  /** When the check ran (the server caches it for 30 s). */
  checkedAt: string;
  /** MCP server names and hook events from the tool registry. */
  mcp: string[];
  hooks: string[];
  autostart: AutostartFacts | null;
  /** Why `setup autostart` couldn't be read; null when it was (or the tool has no task). */
  autostartError: string | null;
  /** `tools/<id>/.state` when that folder exists, else null. */
  stateFolder: string | null;
  /** The tool's main log (repo-relative) when it keeps one and the file exists, else null. */
  log: string | null;
}

/** One row of the console's per-tool activity log. */
export interface ActivityRow {
  at: string;
  kind: string;
  text: string;
  /** Labels a page may filter by (mail: account, direction); {} when none. */
  tags?: Readonly<Record<string, string>>;
}

/** The `activity` part: newest first, `more` when older rows exist. */
export interface ActivityPage {
  rows: ActivityRow[];
  more: boolean;
}

/** A `setup config --list` row with the file it lives in and its default. */
export interface PageSettingRow extends SettingRow {
  file: string;
  default: unknown;
}

/** One entry of a live list for a settings Select. */
export interface ChoiceOption {
  value: string;
  label: string;
  group: string;
}

/** GET .../choices: a live list for a settings Select. */
export interface ChoiceList {
  options: ChoiceOption[];
  /** After a saved value the list lacks, e.g. "not installed". */
  missing: string;
  /** Why the list is empty; "" when it isn't. */
  empty: string;
}

/** A page read: only the asked parts are present. */
export interface PageRead {
  status?: PagePart<StatusData>;
  settings?: PagePart<PageSettingRow[]>;
  activity?: PagePart<ActivityPage>;
  /** The provider's view JSON, parsed by the page that owns it. */
  view?: PagePart<unknown>;
  advanced?: PagePart<unknown>;
}

/** What POST /api/tools/<tool>/settings answers: setup's JSON as it prints it. */
export interface SettingsSaveResult {
  /** The ids that were saved. */
  set: string[];
  /** Refused ids and why. */
  errors: Record<string, string>;
  /** Steps setup re-ran for a change, by id, as their titles. */
  reruns: Record<string, string>;
  placeholdersLeft: string[];
  messages: string[];
}
