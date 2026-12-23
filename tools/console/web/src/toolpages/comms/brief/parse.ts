// Parses the brief provider's JSON (`view`, `advanced`) at the page's boundary. Every field is
// untrusted until it passes a check here; an entry without a seq and a ref is dropped, any
// other odd field reads as empty. Titles, details and sources come from sessions and
// producers (some from mail or texts): they only ever render as text.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";

/** Where the owner is, as the brief knows (`here`, `away` or `asleep`). */
export interface You {
  state: string;
  endsAt: string | null;
  note: string;
  isEndGiven: boolean;
}

/** One brief entry. */
export interface BriefEntry {
  seq: number;
  /** The handle Main and the owner use (`W3`). */
  ref: string;
  at: string | null;
  /** `waiting`, `decision`, `heads_up`, `new` or `done`. */
  kind: string;
  title: string;
  detail: string;
  /** `urgent`, `high`, `normal` or `low`. */
  priority: string;
  /** Its text came from outside (mail, texts, invites). */
  isUntrusted: boolean;
  source: string;
  /** A decision with an undo (the undo itself stays with Main). */
  hasUndo: boolean;
}

/** The brief page's view. */
export interface BriefData {
  you: You;
  /** The bookmark: the newest seq the owner has seen. */
  through: number;
  /** The newest seq among the entries shown (0 for none). */
  latestSeq: number;
  entries: BriefEntry[];
  /** Open, non-stale waits: what "needs you" counts (compose's count, not a recount). */
  needsYou: number;
  /** The stale waits (untouched for a while), newest first; may be cut short of the count. */
  stale: BriefEntry[];
  staleCount: number;
  /** How many days untouched makes a wait stale. */
  staleAfterDays: number;
}

/** The brief page's `advanced` data. */
export interface BriefAdvancedData {
  logPath: string;
  logLines: number;
  entries: number;
  compactedAt: string | null;
  bookmark: number;
  deliveries: {
    kept: number;
    last: { surface: string; at: string | null; ackedAt: string | null } | null;
  };
  hookLog: string;
  hookTail: string[];
  away: { state: string; endsAt: string | null; isEndGiven: boolean; sinceSeq: number };
}

function parseYou(raw: unknown): You {
  const you = isDict(raw) ? raw : {};
  return {
    state: stringOr(you.state, "here"),
    endsAt: stringOr(you.ends_at, null),
    note: stringOr(you.note, ""),
    isEndGiven: you.end_given === true,
  };
}

/** Entry rows from a JSON list; a row without a seq and a ref is dropped. */
function parseEntries(raw: unknown): BriefEntry[] {
  return dictList(raw)
    .filter((row) => numberOrNull(row.seq) !== null && typeof row.ref === "string")
    .map((row) => ({
      seq: numberOrNull(row.seq) ?? 0,
      ref: stringOr(row.ref, ""),
      at: stringOr(row.at, null),
      kind: stringOr(row.kind, ""),
      title: stringOr(row.title, ""),
      detail: stringOr(row.detail, ""),
      priority: stringOr(row.priority, "normal"),
      isUntrusted: row.untrusted === true,
      source: stringOr(row.source, ""),
      hasUndo: row.has_undo === true,
    }));
}

/** The `view` JSON; an empty brief when it isn't the expected object. */
export function parseBrief(raw: unknown): BriefData {
  const view = isDict(raw) ? raw : {};
  return {
    you: parseYou(view.you),
    through: numberOrNull(view.through) ?? 0,
    latestSeq: numberOrNull(view.latest_seq) ?? 0,
    entries: parseEntries(view.entries),
    needsYou: numberOrNull(view.needs_you) ?? 0,
    stale: parseEntries(view.stale),
    staleCount: numberOrNull(view.stale_count) ?? 0,
    staleAfterDays: numberOrNull(view.stale_after_days) ?? 0,
  };
}

/** The `advanced` JSON; null when there is none (not read yet, or not an object). */
export function parseBriefAdvanced(raw: unknown): BriefAdvancedData | null {
  if (!isDict(raw)) return null;
  const deliveries = isDict(raw.deliveries) ? raw.deliveries : {};
  const last = isDict(deliveries.last) ? deliveries.last : null;
  const away = isDict(raw.away) ? raw.away : {};
  return {
    logPath: stringOr(raw.log_path, ""),
    logLines: numberOrNull(raw.log_lines) ?? 0,
    entries: numberOrNull(raw.entries) ?? 0,
    compactedAt: stringOr(raw.compacted_at, null),
    bookmark: numberOrNull(raw.bookmark) ?? 0,
    deliveries: {
      kept: numberOrNull(deliveries.kept) ?? 0,
      last: last
        ? {
            surface: stringOr(last.surface, ""),
            at: stringOr(last.at, null),
            ackedAt: stringOr(last.acked_at, null),
          }
        : null,
    },
    hookLog: stringOr(raw.hook_log, ""),
    hookTail: Array.isArray(raw.hook_tail)
      ? raw.hook_tail.filter((line): line is string => typeof line === "string")
      : [],
    away: {
      state: stringOr(away.state, "here"),
      endsAt: stringOr(away.ends_at, null),
      isEndGiven: away.end_given === true,
      sinceSeq: numberOrNull(away.since_seq) ?? 0,
    },
  };
}
