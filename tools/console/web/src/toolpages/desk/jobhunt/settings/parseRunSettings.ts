// Parses the job runner's settings JSON (GET /api/tools/jobhunt/run-settings, the `jobhunt show
// --json` object plus `available`) at the page's boundary. Every field is untrusted until it
// passes a check here; a payload that is missing a block or has a wrong type reads as null.
import { dictList, isDict, numberOrNull, stringOr } from "../../../../api";

export type ScheduleMode = "times" | "every";
export type TaskState = "on" | "off" | "missing" | "unknown";

export interface ScheduleBlock {
  mode: ScheduleMode;
  times: string[];
  days: string[];
  everyHours: number;
  start: string;
  end: string;
}

export interface PauseBlock {
  paused: boolean;
  /** `YYYY-MM-DD`, or null. */
  until: string | null;
}

export interface RunBlock {
  perRun: number;
  searchRounds: number;
  model: string;
  locations: string[];
  roles: string[];
}

/** The field, level ("" unset) and job sources; saved inside the run block. */
export interface WorkBlock {
  field: string;
  level: string;
  sources: string[];
}

export interface ScanBlock {
  titleWords: string[];
  excludeWords: string[];
  searches: string[];
}

/** The blocks the page edits and saves. `work` and `scan` are null when the CLI has none. */
export interface SettingsBlocks {
  schedule: ScheduleBlock;
  pause: PauseBlock;
  run: RunBlock;
  work: WorkBlock | null;
  scan: ScanBlock | null;
}

export interface SourceChoice {
  id: string;
  description: string;
}

export interface LevelChoice {
  value: string;
  label: string;
}

export interface Limits {
  perRun: [number, number];
  searchRounds: [number, number];
  maxTimes: number;
  everyHours: number[];
  maxChips: number;
  chipChars: number;
  noteChars: number;
  maxNotes: number;
  maxSources: number;
  sourceChars: number;
  maxWords: number;
  maxSearches: number;
  days: string[];
}

export interface ModelRow {
  value: string;
  /** The server's label (`sonnet (recommended)`). */
  label: string;
  reason: string | null;
}

export interface OwnerNote {
  id: string;
  /** Local `YYYY-MM-DDTHH:MM:SS`. */
  at: string;
  text: string;
  file: string | null;
}

export interface RunSettingsView {
  settings: SettingsBlocks;
  limits: Limits;
  models: ModelRow[];
  words: { schedule: string; pause: string | null; warnings: string[] };
  nextRun: string | null;
  task: TaskState;
  notes: OwnerNote[];
  notesUnreadable: number;
  configError: string | null;
  levels: LevelChoice[];
  sourceChoices: SourceChoice[];
  /** Plain names of what a run still needs. */
  missing: string[];
}

/** What the GET answers: the settings, or why this edition has none. */
export type RunSettingsRead =
  { available: true; view: RunSettingsView } | { available: false; words: string };

const TASK_STATES: readonly TaskState[] = ["on", "off", "missing", "unknown"];

const texts = (value: unknown): string[] | null =>
  Array.isArray(value) && value.every((item) => typeof item === "string")
    ? (value as string[])
    : null;

const pair = (value: unknown): [number, number] | null => {
  const [low, high] = Array.isArray(value) ? value : [];
  const a = numberOrNull(low);
  const b = numberOrNull(high);
  return a === null || b === null ? null : [a, b];
};

function parseSchedule(d: unknown): ScheduleBlock | null {
  if (!isDict(d)) return null;
  const times = texts(d.times);
  const days = texts(d.days);
  const everyHours = numberOrNull(d.every_hours);
  const mode = d.mode === "times" || d.mode === "every" ? d.mode : null;
  if (!mode || !times || !days || everyHours === null) return null;
  return { mode, times, days, everyHours, start: stringOr(d.start, ""), end: stringOr(d.end, "") };
}

function parseRun(d: unknown): RunBlock | null {
  if (!isDict(d)) return null;
  const perRun = numberOrNull(d.per_run);
  const searchRounds = numberOrNull(d.search_rounds);
  const locations = texts(d.locations);
  const roles = texts(d.roles);
  const model = stringOr(d.model, null);
  if (perRun === null || searchRounds === null || !locations || !roles || model === null) {
    return null;
  }
  return { perRun, searchRounds, model, locations, roles };
}

function parseWork(d: unknown): WorkBlock | null {
  if (!isDict(d)) return null;
  const sources = texts(d.sources);
  const field = stringOr(d.field, null);
  const level = stringOr(d.level, null);
  return sources && field !== null && level !== null ? { field, level, sources } : null;
}

function parseScan(d: unknown): ScanBlock | null {
  if (!isDict(d)) return null;
  const titleWords = texts(d.title_words);
  const excludeWords = texts(d.exclude_words);
  const searches = texts(d.searches);
  return titleWords && excludeWords && searches ? { titleWords, excludeWords, searches } : null;
}

function parseSettings(d: unknown): SettingsBlocks | null {
  if (!isDict(d) || !isDict(d.pause)) return null;
  const schedule = parseSchedule(d.schedule);
  const run = parseRun(d.run);
  if (!schedule || !run) return null;
  const until = stringOr(d.pause.until, null);
  return {
    schedule,
    pause: { paused: d.pause.paused === true, until },
    run,
    work: parseWork(d.run),
    scan: parseScan(d.scan),
  };
}

function parseLimits(d: unknown): Limits | null {
  if (!isDict(d)) return null;
  const perRun = pair(d.per_run);
  const searchRounds = pair(d.search_rounds);
  const everyHours = Array.isArray(d.every_hours) ? d.every_hours.map(numberOrNull) : [];
  const days = texts(d.days);
  const counts = [d.max_times, d.max_chips, d.chip_chars, d.note_chars, d.max_notes].map(
    numberOrNull,
  );
  if (!perRun || !searchRounds || !days || counts.includes(null)) return null;
  if (everyHours.length === 0 || everyHours.includes(null)) return null;
  const [maxTimes, maxChips, chipChars, noteChars, maxNotes] = counts as number[];
  return {
    perRun,
    searchRounds,
    maxTimes,
    everyHours: everyHours as number[],
    maxChips,
    chipChars,
    noteChars,
    maxNotes,
    // Absent from an older CLI, whose page shows none of the lists these bound.
    maxSources: numberOrNull(d.max_sources) ?? 0,
    sourceChars: numberOrNull(d.source_chars) ?? 0,
    maxWords: numberOrNull(d.max_words) ?? 0,
    maxSearches: numberOrNull(d.max_searches) ?? 0,
    days,
  };
}

const modelRow = (d: Record<string, unknown>): ModelRow | null =>
  typeof d.value === "string"
    ? {
        value: d.value,
        label: stringOr(d.label, d.value),
        reason: stringOr(d.reason, null),
      }
    : null;

/** Notes the page can show: a string id, time and text (the file name may be null). */
export function parseNotes(value: unknown): OwnerNote[] {
  return dictList(value).flatMap((d) =>
    typeof d.id === "string" && typeof d.at === "string" && typeof d.text === "string"
      ? [{ id: d.id, at: d.at, text: d.text, file: stringOr(d.file, null) }]
      : [],
  );
}

function parseView(d: Record<string, unknown>): RunSettingsView | null {
  const settings = parseSettings(d.settings);
  const limits = parseLimits(d.limits);
  const words = isDict(d.words) ? d.words : null;
  const task = TASK_STATES.find((state) => state === d.task);
  if (!settings || !limits || !words || !task) return null;
  return {
    settings,
    limits,
    models: dictList(d.models).flatMap((row) => modelRow(row) ?? []),
    words: {
      // The words are the server's, shown as text; a missing line reads as empty.
      schedule: stringOr(words.schedule, ""),
      pause: stringOr(words.pause, null),
      warnings: texts(words.warnings) ?? [],
    },
    nextRun: stringOr(d.next_run, null),
    task,
    notes: parseNotes(d.notes),
    notesUnreadable: numberOrNull(d.notes_unreadable) ?? 0,
    configError: stringOr(d.config_error, null),
    levels: dictList(d.levels).flatMap((row) =>
      typeof row.value === "string"
        ? [{ value: row.value, label: stringOr(row.label, row.value) }]
        : [],
    ),
    sourceChoices: dictList(d.sources).flatMap((row) =>
      typeof row.id === "string"
        ? [{ id: row.id, description: stringOr(row.description, "") }]
        : [],
    ),
    missing: texts(d.missing) ?? [],
  };
}

/** The GET's answer, or null when it isn't one the page can use. */
export function parseRunSettings(data: unknown): RunSettingsRead | null {
  if (!isDict(data)) return null;
  if (data.available === false) {
    return { available: false, words: stringOr(data.words, "Run settings aren't available.") };
  }
  const view = data.available === true ? parseView(data) : null;
  return view && { available: true, view };
}
