// The Advanced block's data and words (ds7 6), all pure: the provider's `advanced` JSON as the
// page reads it, the allowed-commands list and the edits to it, and the state line. A list is
// `name -> argv`; the page never builds a shell string, only `[tool, ...words]`.
import { isDict, numberOrNull, stringOr } from "../../../../api";
import { parseApprovalState, parseCaps, parseCommands } from "../data/parse";
import type { ApprovalState, Caps } from "../data/types";
import { dateClock } from "../data/whenWords";
import type { MarkShape } from "../../../../ui";

/** The allowed commands: name to argv. */
export type CommandList = Readonly<Record<string, readonly string[]>>;

/** One list row. */
export interface CommandEntry {
  name: string;
  argv: readonly string[];
}

/** The scheduler's own entry-name rule (`ENTRY_NAME`); a convenience check, the scheduler decides. */
export const NAME_PATTERN = /^[a-z0-9_-]{1,40}$/;

/** The provider's `advanced` part, parsed. */
export interface AdvancedView {
  commands: CommandList;
  state: ApprovalState;
  approvedAt: string | null;
  error: string;
  toolClis: string[];
  usedBy: Readonly<Record<string, number>>;
  caps: Caps;
  configPath: string;
}

/** The provider's `advanced` JSON as the page's data; null while it hasn't been read. Never throws. */
export function parseAdvanced(raw: unknown): AdvancedView | null {
  if (!isDict(raw)) return null;
  const usedBy: Record<string, number> = {};
  for (const [name, count] of Object.entries(isDict(raw.used_by) ? raw.used_by : {})) {
    usedBy[name] = numberOrNull(count) ?? 0;
  }
  return {
    commands: parseCommands(raw.commands),
    state: parseApprovalState(raw.state),
    approvedAt: stringOr(raw.approved_at, null),
    error: stringOr(raw.error, ""),
    toolClis: stringsOf(raw.tool_clis),
    usedBy,
    caps: parseCaps(raw.caps),
    configPath: stringOr(raw.config_path, ""),
  };
}

const stringsOf = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((word): word is string => typeof word === "string") : [];

/** The list's rows in name order. */
export function rowsOf(commands: CommandList): CommandEntry[] {
  return Object.keys(commands)
    .sort()
    .map((name) => ({ name, argv: commands[name] }));
}

/** `[tool, ...words]` from the Arguments text (split on runs of spaces, passed as-is). */
export function argvOf(tool: string, argsText: string): string[] {
  return [tool, ...argsText.split(/\s+/).filter(Boolean)];
}

/** The list with `name` set to `argv`; `replacing` is the old name when an edit renames. */
export function withEntry(
  list: CommandList,
  name: string,
  argv: readonly string[],
  replacing?: string,
): CommandList {
  const next = { ...list, [name]: argv };
  if (replacing !== undefined && replacing !== name) delete next[replacing];
  return next;
}

/** The list without `name`. */
export function withoutEntry(list: CommandList, name: string): CommandList {
  const next = { ...list };
  delete next[name];
  return next;
}

/** Whether two lists hold the same names and argv (order of names doesn't matter). */
export function isSameList(a: CommandList, b: CommandList): boolean {
  const names = Object.keys(a);
  return (
    names.length === Object.keys(b).length &&
    names.every((name) => name in b && a[name].join("\0") === b[name].join("\0"))
  );
}

/** `used by 1 schedule`, `used by 3 schedules`, `not used yet`. */
export function usedByWords(count: number): string {
  if (count <= 0) return "not used yet";
  return `used by ${count} ${count === 1 ? "schedule" : "schedules"}`;
}

const countWords = (n: number): string => `${n} ${n === 1 ? "command" : "commands"}`;

/** `10 Dec 14:02` from an ISO time; "" when it can't be read. */
function approvedWords(iso: string | null): string {
  const when = new Date(iso ?? "");
  if (!Number.isFinite(when.getTime())) return "";
  return dateClock(when);
}

/** The state line: a mark and 600 words (ds7 6's three lines, or the read failure). */
export function stateLine(view: AdvancedView): {
  shape: MarkShape;
  tone: "ok" | "warn" | "error";
  words: string;
} {
  const count = countWords(Object.keys(view.commands).length);
  if (view.state === "approved") {
    const when = approvedWords(view.approvedAt);
    return {
      shape: "disc",
      tone: "ok",
      words: `Approved · ${count}${when ? ` · approved ${when}` : ""}`,
    };
  }
  if (view.state === "notApproved")
    return { shape: "diamond", tone: "warn", words: `Not yet approved · ${count}` };
  if (view.state === "changed")
    return { shape: "diamond", tone: "warn", words: `Changed outside the dialog · ${count}` };
  const why = view.error || "no reason given";
  return { shape: "cross", tone: "error", words: `Couldn't read the allowed commands: ${why}` };
}

const EXPLAIN: Record<ApprovalState, string> = {
  approved:
    "A tool-command schedule may name any of these. Changing the list asks on this PC's desktop.",
  notApproved:
    'Nothing with a tool command runs until this list is approved: each run is skipped with "not yet approved". Approve opens a dialog on this PC\'s desktop, not in the browser; Allow there records the list as approved.',
  changed:
    'config.toml no longer matches what was approved, so tool-command runs are skipped as "allowed commands changed outside the dialog". Look the list over, then approve it again.',
  unknown: "",
};

/** The line under the state line. */
export const explainWords = (state: ApprovalState): string => EXPLAIN[state];
