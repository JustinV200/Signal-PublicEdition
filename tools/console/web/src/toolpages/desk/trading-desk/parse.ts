// Parses the trading desk provider's JSON (`view`, `advanced`) at the page's boundary. Every
// field is untrusted until it passes a check here; a book without a name is dropped and any
// other odd field reads as empty, never as a throw. Money stays a decimal string until shown.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";

/** A value the daemon sends as a string or a number, as text; null when it is neither. */
function textOrNull(value: unknown): string | null {
  if (typeof value === "string") return value;
  return typeof value === "number" && Number.isFinite(value) ? String(value) : null;
}

/** A position's reasoning from the daemon: who wrote the fields, and the fields themselves. */
export interface Reasoning {
  /** The one-liner, e.g. `Catalyst: … · Why: …`; empty when the daemon sent none. */
  line: string;
  catalyst: string;
  why: string;
  risks: string;
  exitPlan: string;
  sizing: string;
  rationale: string;
  pricedIn: string;
  reviewNote: string;
  /** `none`: an older thesis that hasn't been summarised yet. */
  by: "decider" | "summarised" | "none";
  horizon: string;
  expectedGainPct: number | null;
  /** 0 to 1. */
  probability: number | null;
  tradeSource: string;
}

/** One open position. */
export interface Position {
  symbol: string;
  qty: string | null;
  entry: string | null;
  now: string | null;
  unrealizedPl: string | null;
  /** Null when no open trade holds it (a hand-made or adopted position). */
  stop: string | null;
  target: string | null;
  usageOut: string | null;
  /** Null when the daemon sent none (an older daemon, or a position without a thesis). */
  reasoning: Reasoning | null;
}

/** One book: from the daemon (live numbers), or from the config (pot and set-aside only). */
export interface Book {
  name: string;
  /** `PAPER` or `LIVE`. */
  mode: string;
  preset: string;
  isPaused: boolean;
  isHalted: boolean;
  lastCycle: string | null;
  lastTrigger: string | null;
  lastError: string | null;
  /** The account couldn't be read: the daemon's words. */
  error: string | null;
  equity: string | null;
  dayOpenEquity: string | null;
  pnl: string | null;
  pnlPct: string | null;
  buyingPower: string | null;
  positions: Position[];
  pot: string | null;
  setAside: string | null;
}

/** The `trading-desk check` words the page shows when it can't show live books. */
export interface DeskCheck {
  words: string;
  fix: string | null;
  command: string | null;
}

/** The page's `view`. */
export interface TradingView {
  check: DeskCheck;
  /** `daemon` (live) or `config` (the daemon is down). */
  source: "daemon" | "config";
  isUsageOut: boolean;
  staleSources: string[];
  /** Why the live numbers couldn't be read while the daemon is up; null otherwise. */
  daemonError: string | null;
  books: Book[];
}

/** One `stats` row: one book and one source tag. */
export interface StatsRow {
  book: string;
  source: string;
  open: number;
  closed: number;
  scored: number;
  wins: number;
  pnlCents: number;
}

/** One of the four `.state` files. */
export interface StateFile {
  label: string;
  path: string;
  exists: boolean;
  modified: string | null;
}

/** The page's `advanced` data. */
export interface TradingAdvancedData {
  rows: StatsRow[];
  /** The stats note shown when there are no rows; null when there is none. */
  statsWords: string | null;
  statsError: string | null;
  files: StateFile[];
}

const REASONING_BY = new Set(["decider", "summarised"]);

/** The reasoning keys; null unless `reasoning_by` is there (only positions with a thesis have it). */
function parseReasoning(row: Record<string, unknown>): Reasoning | null {
  if (typeof row.reasoning_by !== "string") return null;
  return {
    line: stringOr(row.reason_line, ""),
    catalyst: stringOr(row.catalyst, ""),
    why: stringOr(row.why, ""),
    risks: stringOr(row.risks, ""),
    exitPlan: stringOr(row.exit_plan, ""),
    sizing: stringOr(row.sizing, ""),
    rationale: stringOr(row.rationale, ""),
    pricedIn: stringOr(row.priced_in, ""),
    reviewNote: stringOr(row.review_note, ""),
    by: REASONING_BY.has(row.reasoning_by) ? (row.reasoning_by as Reasoning["by"]) : "none",
    horizon: stringOr(row.horizon, ""),
    expectedGainPct: numberOrNull(row.expected_gain_pct),
    probability: numberOrNull(row.probability),
    tradeSource: stringOr(row.trade_source, ""),
  };
}

function parsePosition(row: Record<string, unknown>): Position {
  return {
    symbol: stringOr(row.symbol, ""),
    qty: textOrNull(row.qty),
    entry: textOrNull(row.entry),
    now: textOrNull(row.now),
    unrealizedPl: textOrNull(row.unrealized_pl),
    stop: textOrNull(row.stop),
    target: textOrNull(row.target),
    usageOut: textOrNull(row.usage_out),
    reasoning: parseReasoning(row),
  };
}

function parseBook(row: Record<string, unknown>): Book {
  return {
    name: stringOr(row.name, ""),
    mode: stringOr(row.mode, ""),
    preset: stringOr(row.preset, ""),
    isPaused: row.paused === true,
    isHalted: row.halted === true,
    lastCycle: stringOr(row.last_cycle, null),
    lastTrigger: stringOr(row.last_trigger, null),
    lastError: stringOr(row.last_error, null),
    error: stringOr(row.error, null),
    equity: textOrNull(row.equity),
    dayOpenEquity: textOrNull(row.day_open_equity),
    pnl: textOrNull(row.pnl),
    pnlPct: textOrNull(row.pnl_pct),
    buyingPower: textOrNull(row.buying_power),
    positions: dictList(row.positions).map(parsePosition),
    pot: textOrNull(row.pot),
    setAside: textOrNull(row.set_aside),
  };
}

/** The `view` JSON; null when it isn't the expected object. */
export function parseTradingView(raw: unknown): TradingView | null {
  if (!isDict(raw) || !isDict(raw.check)) return null;
  return {
    check: {
      words: stringOr(raw.check.words, ""),
      fix: stringOr(raw.check.fix, null),
      command: stringOr(raw.check.command, null),
    },
    source: raw.source === "daemon" ? "daemon" : "config",
    isUsageOut: raw.usage_out === true,
    staleSources: Array.isArray(raw.stale_sources)
      ? raw.stale_sources.filter((s): s is string => typeof s === "string")
      : [],
    daemonError: stringOr(raw.daemon_error, null),
    books: dictList(raw.books)
      .filter((row) => typeof row.name === "string" && row.name !== "")
      .map(parseBook),
  };
}

/** The `advanced` JSON; null when it isn't an object. */
export function parseTradingAdvanced(raw: unknown): TradingAdvancedData | null {
  if (!isDict(raw)) return null;
  const stats = isDict(raw.stats) ? raw.stats : {};
  return {
    rows: dictList(stats.rows).map((row) => ({
      book: stringOr(row.book, ""),
      source: stringOr(row.source, ""),
      open: numberOrNull(row.open) ?? 0,
      closed: numberOrNull(row.closed) ?? 0,
      scored: numberOrNull(row.scored) ?? 0,
      wins: numberOrNull(row.wins) ?? 0,
      pnlCents: numberOrNull(row.pnl_cents) ?? 0,
    })),
    statsWords: stringOr(stats.words, null),
    statsError: stringOr(raw.stats_error, null),
    files: dictList(raw.files).map((file) => ({
      label: stringOr(file.label, ""),
      path: stringOr(file.path, ""),
      exists: file.exists === true,
      modified: stringOr(file.modified, null),
    })),
  };
}
