// Checks the Scheduler provider's `view` JSON at the page's boundary. Every field is
// untrusted until it passes a check here; it never throws. A row without a key or with an
// unknown kind is dropped, an unknown state reads `ended`, an unknown result reads null,
// and a missing health check reads as not ok (so writes stay off).
import { dictList, isDict, numberOrNull, stringOr } from "../../../../api";
import { parseRow } from "./parseRow";
import type { ApprovalState, Caps, SchedulerCheck, SchedulerView } from "./types";

const APPROVALS: Record<string, ApprovalState> = {
  approved: "approved",
  not_approved: "notApproved",
  changed: "changed",
};
const NO_CHECK = "the console sent no health check";
const DEFAULT_CAPS: Caps = {
  globalRunsPerHour: 30,
  minIntervalMinutes: 5,
  catchupHours: 12,
  fiveHourPct: 90,
  weeklyPct: 90,
};

type Dict = Record<string, unknown>;
// Own keys only, so a value like "constructor" never resolves to an inherited function.
const lookup = <T>(map: Record<string, T>, key: unknown): T | undefined =>
  typeof key === "string" && Object.hasOwn(map, key) ? map[key] : undefined;
const dictOr = (value: unknown): Dict => (isDict(value) ? value : {});
const nullableString = (value: unknown): string | null => stringOr(value, null);

function parseCheck(value: unknown): SchedulerCheck {
  if (!isDict(value)) return { ok: false, words: NO_CHECK, fix: "", command: "" };
  return {
    ok: value.ok === true,
    words: stringOr(value.words, NO_CHECK),
    fix: stringOr(value.fix, ""),
    command: stringOr(value.command, ""),
  };
}

/** The allowed commands: name to argv; an entry whose argv isn't a list of strings is dropped. */
export function parseCommands(value: unknown): Record<string, string[]> {
  const commands: Record<string, string[]> = {};
  for (const [name, argv] of Object.entries(dictOr(value))) {
    if (Array.isArray(argv) && argv.every((part) => typeof part === "string")) {
      commands[name] = argv as string[];
    }
  }
  return commands;
}

/** The scheduler's five caps; any that can't be read take their default. */
export function parseCaps(value: unknown): Caps {
  const caps = dictOr(value);
  const read = (key: string, fallback: number) => numberOrNull(caps[key]) ?? fallback;
  return {
    globalRunsPerHour: read("global_runs_per_hour", DEFAULT_CAPS.globalRunsPerHour),
    minIntervalMinutes: read("min_interval_minutes", DEFAULT_CAPS.minIntervalMinutes),
    catchupHours: read("catchup_hours", DEFAULT_CAPS.catchupHours),
    fiveHourPct: read("five_hour_pct", DEFAULT_CAPS.fiveHourPct),
    weeklyPct: read("weekly_pct", DEFAULT_CAPS.weeklyPct),
  };
}

/** An approval state word (`not_approved` reads `notApproved`); anything else reads `unknown`. */
export function parseApprovalState(value: unknown): ApprovalState {
  return lookup(APPROVALS, value) ?? "unknown";
}

/** The `view` JSON as the page's data; unreadable parts take their safe values. */
export function parseSchedulerView(raw: unknown): SchedulerView {
  const view = dictOr(raw);
  const approval = dictOr(view.approval);
  return {
    rows: dictList(view.rows).flatMap((row) => parseRow(row) ?? []),
    check: parseCheck(view.check),
    approval: {
      state: parseApprovalState(approval.state),
      approvedAt: nullableString(approval.approved_at),
      error: stringOr(approval.error, ""),
    },
    commands: parseCommands(view.commands),
    caps: parseCaps(view.caps),
    platform: view.platform === "linux" ? "linux" : "windows",
    failedSources: Array.isArray(view.failed_sources)
      ? view.failed_sources.filter((id): id is string => typeof id === "string")
      : [],
  };
}
