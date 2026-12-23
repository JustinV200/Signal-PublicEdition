// Parses a tool page's replies. Every value is untrusted until it passes a
// check here; a part that is malformed becomes a failed part with plain words
// (never a throw), so the page keeps rendering the parts that are fine.
import { dictList, isDict, numberOrNull, stringOr } from "../parseFields";
import { parseHealth, parseSettings } from "../setup";
import type {
  ActivityPage,
  AutostartFacts,
  AutostartWhen,
  ChoiceList,
  PagePart,
  PageRead,
  PageSettingRow,
  PartError,
  SettingsSaveResult,
  StatusData,
} from "./types";

const UNREADABLE_PART = "the console sent a page part it couldn't read";
const AUTOSTART_STATES = ["on", "off", "missing"] as const;

function strings(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : [];
}

function stringMap(value: unknown): Record<string, string> {
  if (!isDict(value)) return {};
  return Object.fromEntries(
    Object.entries(value).filter(
      (entry): entry is [string, string] => typeof entry[1] === "string",
    ),
  );
}

/** A part's failure in words; used for malformed parts and whole-request failures. */
export function partError(error: string, fix = "", command = ""): PartError {
  return { error, fix, command };
}

/** A task's `when` (`setup autostart`); null when it isn't an object. */
function parseWhen(value: unknown): AutostartWhen | null {
  if (!isDict(value)) return null;
  return {
    kind: stringOr(value.kind, "other"),
    times: strings(value.times),
    minutes: numberOrNull(value.minutes),
  };
}

function parseAutostart(value: unknown): AutostartFacts | null {
  if (!isDict(value)) return null;
  return {
    name: stringOr(value.name, ""),
    state: AUTOSTART_STATES.find((s) => s === value.state) ?? "missing",
    running: value.running === true,
    nextRun: stringOr(value.next_run, null),
    lastRun: stringOr(value.last_run, null),
    lastResult: stringOr(value.last_result, null),
    when: parseWhen(value.when),
  };
}

/** The `status` part's data; throws when it isn't an object. */
export function parseStatusData(raw: unknown): StatusData {
  if (!isDict(raw)) throw new Error(UNREADABLE_PART);
  return {
    row: isDict(raw.row) ? (parseHealth([raw.row])[0] ?? null) : null,
    checkedAt: stringOr(raw.checked_at, ""),
    mcp: strings(raw.mcp),
    hooks: strings(raw.hooks),
    autostart: parseAutostart(raw.autostart),
    autostartError: stringOr(raw.autostart_error, null),
    stateFolder: stringOr(raw.state_folder, null),
    log: stringOr(raw.log, null),
  };
}

/** A row's tags: only the string values of a dict; {} for anything else. */
function stringTags(raw: unknown): Record<string, string> {
  if (!isDict(raw)) return {};
  const tags: Record<string, string> = {};
  for (const [key, value] of Object.entries(raw)) if (typeof value === "string") tags[key] = value;
  return tags;
}

/** The `activity` part's data; rows without text are dropped. */
export function parseActivity(raw: unknown): ActivityPage {
  if (!isDict(raw)) throw new Error(UNREADABLE_PART);
  const rows = dictList(raw.rows)
    .filter((row) => typeof row.at === "string" && typeof row.text === "string")
    .map((row) => ({
      at: stringOr(row.at, ""),
      kind: stringOr(row.kind, ""),
      text: stringOr(row.text, ""),
      tags: stringTags(row.tags),
    }));
  return { rows, more: raw.more === true };
}

/** `setup config --list` rows, each with its `file` and `default`. */
export function parsePageSettings(raw: unknown): PageSettingRow[] {
  if (!Array.isArray(raw)) throw new Error(UNREADABLE_PART);
  const originals = new Map(dictList(raw).map((row) => [row.id, row] as const));
  return parseSettings(raw).map((row) => {
    const original = originals.get(row.id);
    return { ...row, file: stringOr(original?.file, ""), default: original?.default };
  });
}

/** POST settings' reply: setup's JSON as printed, with anything missing as empty. */
export function parseSaveResult(raw: unknown): SettingsSaveResult {
  const dict = isDict(raw) ? raw : {};
  return {
    set: strings(dict.set),
    errors: stringMap(dict.errors),
    reruns: stringMap(dict.reruns),
    placeholdersLeft: strings(dict.placeholders_left),
    messages: strings(dict.messages),
  };
}

/** A live Select list's data; throws when it has no options array. Malformed options are dropped. */
export function parseChoiceList(raw: unknown): ChoiceList {
  if (!isDict(raw) || !Array.isArray(raw.options)) throw new Error(UNREADABLE_PART);
  return {
    options: dictList(raw.options)
      .filter((o) => typeof o.value === "string" && typeof o.label === "string")
      .map((o) => ({
        value: stringOr(o.value, ""),
        label: stringOr(o.label, ""),
        group: stringOr(o.group, ""),
      })),
    missing: stringOr(raw.missing, "not available"),
    empty: stringOr(raw.empty, ""),
  };
}

/** One part: its data through `parseData`, or a failed part (never a throw). */
export function parsePart<T>(raw: unknown, parseData: (data: unknown) => T): PagePart<T> {
  if (!isDict(raw) || typeof raw.ok !== "boolean") {
    return { ok: false, error: partError(UNREADABLE_PART) };
  }
  if (!raw.ok) {
    const error = stringOr(raw.error, "") || UNREADABLE_PART;
    const failed = partError(error, stringOr(raw.fix, ""), stringOr(raw.command, ""));
    const code = stringOr(raw.code, "");
    return { ok: false, error: code ? { ...failed, code } : failed };
  }
  try {
    return { ok: true, data: parseData(raw.data) };
  } catch {
    return { ok: false, error: partError(UNREADABLE_PART) };
  }
}

const passThrough = (data: unknown): unknown => data;

/** GET page's body: the parts that are present, each parsed. */
export function parsePageRead(raw: unknown): PageRead {
  const dict = isDict(raw) ? raw : {};
  const read: PageRead = {};
  if ("status" in dict) read.status = parsePart(dict.status, parseStatusData);
  if ("settings" in dict) read.settings = parsePart(dict.settings, parsePageSettings);
  if ("activity" in dict) read.activity = parsePart(dict.activity, parseActivity);
  if ("view" in dict) read.view = parsePart(dict.view, passThrough);
  if ("advanced" in dict) read.advanced = parsePart(dict.advanced, passThrough);
  return read;
}

/** The message id of POST chat's `202 {id}`; throws when there is none. */
export function parseChatId(raw: unknown): string {
  const id = isDict(raw) ? stringOr(raw.id, "") : "";
  if (!id) throw new Error("the console sent no message id");
  return id;
}
