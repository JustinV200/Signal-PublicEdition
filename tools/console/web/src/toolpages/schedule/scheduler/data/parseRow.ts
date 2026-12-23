// Checks one list row of the Scheduler provider's `view` JSON (split from `parse.ts`). Every
// key is untrusted: a missing or wrong key reads false / null / [] so a v1 row, or a hostile
// one, can only do less. A row without a key or with an unknown kind is dropped.
import { dictList, isDict, numberOrNull, stringOr } from "../../../../api";
import { parseLink, parseResult } from "../../../../api/scheduler";
import type {
  LastRun,
  ListRow,
  RowState,
  RowWhen,
  SchedulerItem,
  SourceKind,
  ToolOption,
  WhyNot,
} from "./types";
import { consoleClockWords } from "./whenWords";

const STATES: Record<string, RowState> = {
  scheduled: "scheduled",
  watching: "watching",
  paused: "paused",
  blocked: "blocked",
  ended: "ended",
  missing: "missing",
  on: "on",
  not_running: "notRunning",
};
const SOURCES: ReadonlySet<string> = new Set(["scheduler", "agent", "tool", "setup"]);
const MAX_DAILY_TIMES = 6;
const MAX_WORDS_CHARS = 300;
const CLOCK_TIME = /^\d{2}:\d{2}$/;
// u13a's write route refuses an option whose name is a prefix of one of these flags (the CLI would
// read it as that flag), so such an option is dropped here rather than offered and refused.
const RESERVED_FLAGS = ["when", "json", "help"];
const OPTION_TYPES: ReadonlySet<string> = new Set(["bool", "int", "choice", "text"]);

type Dict = Record<string, unknown>;
// Own keys only, so a value like "constructor" never resolves to an inherited function.
const lookup = <T>(map: Record<string, T>, key: unknown): T | undefined =>
  typeof key === "string" && Object.hasOwn(map, key) ? map[key] : undefined;
const dictOr = (value: unknown): Dict => (isDict(value) ? value : {});
const nullableString = (value: unknown): string | null => stringOr(value, null);
/** Words from a tool, cut to the server's own cap; empty or non-text reads null. */
const cappedWords = (value: unknown): string | null => {
  const text = nullableString(value);
  return text ? text.slice(0, MAX_WORDS_CHARS) : null;
};
const sourceOf = (value: unknown): SourceKind =>
  typeof value === "string" && SOURCES.has(value) ? (value as SourceKind) : "scheduler";

function parseLastRun(value: unknown): LastRun | null {
  if (!isDict(value) || typeof value.at !== "string") return null;
  return {
    at: value.at,
    result: parseResult(value.result),
    reason: stringOr(value.reason, ""),
    link: parseLink(value.link),
  };
}

function parseItem(value: unknown): SchedulerItem | null {
  if (!isDict(value) || typeof value.id !== "string") return null;
  return {
    id: value.id,
    name: stringOr(value.name, ""),
    owner: stringOr(value.owner, ""),
    createdBy: stringOr(value.created_by, ""),
    paused: value.paused === true,
    trigger: dictOr(value.trigger),
    action: dictOr(value.action),
    conditions: dictOr(value.conditions),
    limits: dictOr(value.limits),
    cooldownMinutes: numberOrNull(value.cooldown_minutes) ?? 0,
  };
}

/** The `when` of a tool or setup row; an unknown kind or a bad value reads null. */
function parseWhen(value: unknown): RowWhen | null {
  if (!isDict(value)) return null;
  const { kind } = value;
  if ((kind === "time_of_day" || kind === "datetime") && typeof value.value === "string")
    return { kind, value: value.value, tz: nullableString(value.tz) };
  if (kind === "daily" && Array.isArray(value.times)) {
    const times = value.times.filter(
      (time): time is string => typeof time === "string" && CLOCK_TIME.test(time),
    );
    return { kind, times: times.slice(0, MAX_DAILY_TIMES) };
  }
  const minutes = numberOrNull(value.minutes);
  if (kind === "interval" && minutes !== null && minutes > 0) return { kind, minutes };
  return kind === "logon" || kind === "other" ? { kind } : null;
}

/** Whether `value` is a legal value for an option of `type`. */
function isValueOfType(type: string, value: unknown): boolean {
  if (type === "bool") return typeof value === "boolean";
  if (type === "int") return numberOrNull(value) !== null;
  return typeof value === "string";
}

/** One option; one without a valid name, type or value of its type is dropped. */
function parseOption(raw: Dict): ToolOption | null {
  const { name, type, value } = raw;
  if (typeof name !== "string" || name === "" || typeof type !== "string") return null;
  if (!OPTION_TYPES.has(type) || !isValueOfType(type, value)) return null;
  if (RESERVED_FLAGS.some((flag) => flag.startsWith(name))) return null;
  const option: ToolOption = {
    name,
    label: stringOr(raw.label, name),
    type: type as ToolOption["type"],
    value: value as ToolOption["value"],
  };
  const min = numberOrNull(raw.min);
  const max = numberOrNull(raw.max);
  const maxChars = numberOrNull(raw.max_chars);
  if (min !== null) option.min = min;
  if (max !== null) option.max = max;
  if (maxChars !== null) option.maxChars = maxChars;
  if (type === "choice" && Array.isArray(raw.choices))
    option.choices = raw.choices.filter((choice): choice is string => typeof choice === "string");
  return option;
}

function parseWhyNot(value: unknown): WhyNot {
  const why = dictOr(value);
  const words = (key: string) => {
    const text = nullableString(why[key]);
    return text === "" ? null : text;
  };
  return { pause: words("pause"), run: words("run"), remove: words("remove"), edit: words("edit") };
}

/** One row of the view's list, or null when it has no key or an unknown kind. */
export function parseRow(row: Dict): ListRow | null {
  const key = stringOr(row.key, "");
  if (key === "") return null;
  const common = { key, source: sourceOf(row.source), sourceLabel: stringOr(row.source_label, "") };
  if (row.kind === "error") return { kind: "error", ...common, error: stringOr(row.error, "") };
  if (row.kind !== "row") return null;
  return {
    kind: "row",
    ...common,
    id: stringOr(row.id, ""),
    itemId: nullableString(row.item_id),
    agent: nullableString(row.agent),
    tool: nullableString(row.tool),
    toolName: stringOr(row.tool_name, ""),
    name: stringOr(row.name, ""),
    triggerWords: consoleClockWords(stringOr(row.trigger_words, "")),
    checkedWords: nullableString(row.checked_words),
    nextRun: nullableString(row.next_run),
    since: nullableString(row.since),
    lastRun: parseLastRun(row.last_run),
    state: lookup(STATES, row.state) ?? "ended",
    endedWords: nullableString(row.ended_words),
    canPause: row.can_pause === true,
    canRunNow: row.can_run_now === true,
    isLogon: row.is_logon === true,
    canRemove: row.can_remove === true,
    canEdit: row.can_edit === true,
    canRestore: row.can_restore === true,
    isProtected: row.is_protected === true,
    whyNot: parseWhyNot(row.why_not),
    when: parseWhen(row.when),
    options: dictList(row.options).flatMap((option) => parseOption(option) ?? []),
    removeImpact: nullableString(row.remove_impact),
    changedOutside: cappedWords(row.changed_outside),
    item: parseItem(row.item),
  };
}
