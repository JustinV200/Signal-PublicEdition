// The Browser rules as the page holds them: the types, the parser for `browser-rules show`'s JSON
// (an untrusted boundary, like parse.ts), the snake_case wire form and the pure draft edits the
// editor makes. Nothing here talks to the server; rulesApi.ts does.
import { dictList, isDict, numberOrNull, stringOr } from "../../../../../api";
import { stringList } from "../../../shared";

export type ProfileId = "desktop" | "jobs" | "docker";
export const PROFILE_IDS: readonly ProfileId[] = ["desktop", "jobs", "docker"];

/** The ask categories, in the order the tool stores them. */
export const CATEGORIES = ["purchase", "send", "delete"] as const;
export type Category = (typeof CATEGORIES)[number];

/** The seven rule keys the tool lets the page change (camelCase of the wire's snake_case). */
export interface Rules {
  allow: string[];
  deny: string[];
  isAllowAll: boolean;
  alwaysConfirm: string[];
  patterns: string[];
  confirmTimeoutS: number;
  noConfirmOrigins: string[];
}

/** The list fields of `Rules` an entry can be added to or removed from. */
export type ListField = "allow" | "deny" | "patterns" | "noConfirmOrigins";

const DEFAULT_TIMEOUT_S = 120;

/** One change the file holds that isn't in force, in the tool's words. */
export interface PendingChange {
  words: string;
  isLooser: boolean;
}

/** One `browser-rules show` answer. `rules` and `fileRules` are null when the file can't be edited. */
export interface RulesRead {
  profile: ProfileId;
  file: string;
  exists: boolean;
  isEditable: boolean;
  problem: string | null;
  rules: Rules | null;
  fileRules: Rules | null;
  baseHash: string | null;
  pending: PendingChange[];
  approval: "approved" | "none" | "unreadable";
  allowSecretFields: boolean;
  check: { isOk: boolean; words: string; fix: string | null };
}

function parseRules(raw: unknown): Rules | null {
  if (!isDict(raw)) return null;
  return {
    allow: stringList(raw.allow),
    deny: stringList(raw.deny),
    isAllowAll: raw.allow_all === true,
    alwaysConfirm: stringList(raw.always_confirm),
    patterns: stringList(raw.patterns),
    confirmTimeoutS: numberOrNull(raw.confirm_timeout_s) ?? DEFAULT_TIMEOUT_S,
    noConfirmOrigins: stringList(raw.no_confirm_origins),
  };
}

/** The `show` JSON; null when it isn't the expected object. */
export function parseRulesRead(raw: unknown): RulesRead | null {
  if (!isDict(raw)) return null;
  const profile = PROFILE_IDS.find((id) => id === raw.profile);
  if (!profile) return null;
  const check = isDict(raw.check) ? raw.check : {};
  const approval =
    raw.approval === "approved" || raw.approval === "unreadable" ? raw.approval : "none";
  return {
    profile,
    file: stringOr(raw.file, ""),
    exists: raw.exists === true,
    isEditable: raw.editable === true,
    problem: stringOr(raw.problem, null),
    rules: parseRules(raw.rules),
    fileRules: parseRules(raw.file_rules),
    baseHash: stringOr(raw.base_hash, null),
    pending: dictList(raw.pending)
      .filter((row) => typeof row.words === "string" && row.words !== "")
      .map((row) => ({ words: stringOr(row.words, ""), isLooser: row.looser === true })),
    approval,
    allowSecretFields: raw.allow_secret_fields === true,
    check: {
      isOk: check.ok === true,
      words: stringOr(check.words, ""),
      fix: stringOr(check.fix, null),
    },
  };
}

/** The rules as the tool's JSON wants them. */
export function toWire(rules: Rules): Record<string, unknown> {
  return {
    allow: rules.allow,
    deny: rules.deny,
    allow_all: rules.isAllowAll,
    always_confirm: rules.alwaysConfirm,
    patterns: rules.patterns,
    confirm_timeout_s: rules.confirmTimeoutS,
    no_confirm_origins: rules.noConfirmOrigins,
  };
}

/** The mode switch changes only `isAllowAll`: the allow list is kept, and comes back. */
export const withMode = (rules: Rules, isAllowAll: boolean): Rules => ({ ...rules, isAllowAll });

/** `rules` with `value` added to `field` (unchanged when it's there). */
export function withEntry(rules: Rules, field: ListField, value: string): Rules {
  return rules[field].includes(value) ? rules : { ...rules, [field]: [...rules[field], value] };
}

/** `rules` without `value` in `field`. */
export const withoutEntry = (rules: Rules, field: ListField, value: string): Rules => ({
  ...rules,
  [field]: rules[field].filter((entry) => entry !== value),
});

/** `rules` with one ask category on or off, kept in the tool's order (purchase, send, delete). */
export function withGate(rules: Rules, category: Category, isOn: boolean): Rules {
  const isAsked = (name: string) => (name === category ? isOn : rules.alwaysConfirm.includes(name));
  return { ...rules, alwaysConfirm: CATEGORIES.filter(isAsked) };
}

export const withTimeout = (rules: Rules, seconds: number): Rules => ({
  ...rules,
  confirmTimeoutS: seconds,
});

const LIST_FIELDS = ["allow", "deny", "patterns", "noConfirmOrigins", "alwaysConfirm"] as const;

/** Entries in exactly one of the two lists. */
function listDifference(a: readonly string[], b: readonly string[]): number {
  const left = new Set(a);
  const right = new Set(b);
  return (
    [...left].filter((x) => !right.has(x)).length + [...right].filter((x) => !left.has(x)).length
  );
}

/** How many separate edits turn `saved` into `draft` (an entry added or removed counts one each). */
export function changeCount(saved: Rules, draft: Rules): number {
  const lists = LIST_FIELDS.reduce(
    (sum, field) => sum + listDifference(saved[field], draft[field]),
    0,
  );
  const mode = saved.isAllowAll === draft.isAllowAll ? 0 : 1;
  const timeout = saved.confirmTimeoutS === draft.confirmTimeoutS ? 0 : 1;
  return lists + mode + timeout;
}

/** True when the two hold the same rules (list order doesn't matter). */
export const isSameRules = (a: Rules, b: Rules): boolean => changeCount(a, b) === 0;
