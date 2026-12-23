// The trading page's words, pure: the tab words, a book's state tag, the summary line and
// the Pause all / Resume all choice. Money is summed from decimal strings and always signed.
import type { MarkShape } from "../../../ui";
import { money, signedMoney, signedPct, toNumber } from "../shared";
import type { Book, TradingView } from "./parse";

const PERCENT = 100;

/** The tag shown in a book's label column. */
export interface BookLook {
  shape: MarkShape;
  word: string;
}

/** The day's P&L over every book the daemon read: dollars and percent of the day-open marks. */
export function dayPnl(books: readonly Book[]): { dollars: number; percent: number } | null {
  let dollars = 0;
  let open = 0;
  let isCounted = false;
  for (const book of books) {
    const pnl = toNumber(book.pnl);
    const start = toNumber(book.dayOpenEquity);
    if (book.error !== null || pnl === null || start === null) continue;
    dollars += pnl;
    open += start;
    isCounted = true;
  }
  return isCounted && open !== 0 ? { dollars, percent: (dollars / open) * PERCENT } : null;
}

/** The tab's words: `1 halted`, else `1 paused`, else `usage out`, else `+3.1% today`; "" when none. */
export function tradingTabWords(view: TradingView): string {
  if (view.source === "config") return "";
  const halted = view.books.filter((book) => book.isHalted).length;
  if (halted > 0) return `${halted} halted`;
  const paused = view.books.filter((book) => book.isPaused).length;
  if (paused > 0) return `${paused} paused`;
  if (view.isUsageOut) return "usage out";
  const pnl = dayPnl(view.books);
  return pnl ? `${signedPct(pnl.percent, 1)} today` : "";
}

/** A book's state word and mark. */
export function bookStateLook(book: Book, source: TradingView["source"]): BookLook {
  if (source === "config") return { shape: "ring", word: "from config" };
  if (book.error !== null) return { shape: "half", word: "can't read the account" };
  if (book.isHalted) return { shape: "cross", word: "halted" };
  if (book.isPaused) return { shape: "square", word: "paused" };
  return { shape: "triangle", word: "trading" };
}

const books = (count: number) => `${count} ${count === 1 ? "book" : "books"}`;

/** The summary line's three parts; the page draws the marks for the last two. */
export function summaryParts(view: TradingView): {
  main: string;
  stale: string | null;
  usageOut: string | null;
} {
  if (view.source === "config") {
    return {
      main: `${books(view.books.length)} from config.toml · daemon down`,
      stale: null,
      usageOut: null,
    };
  }
  const pnl = dayPnl(view.books);
  const day = pnl ? ` · day P&L ${signedMoney(pnl.dollars)} (${signedPct(pnl.percent)})` : "";
  return {
    main: `daemon up · ${books(view.books.length)}${day}`,
    stale: view.staleSources.length > 0 ? `stale ${view.staleSources.join(", ")} feed` : null,
    usageOut: view.isUsageOut
      ? "usage out · the Claude limit is hit: open trades follow their usage-out actions, no new ones until it resets"
      : null,
  };
}

/** Whether every book is paused or halted (the button then reads `Resume all`). */
export function allPausedOrHalted(list: readonly Book[]): boolean {
  return list.length > 0 && list.every((book) => book.isPaused || book.isHalted);
}

/** `$10,312.40 · day +$312.40 (+3.12%)` for a live book; "" when it has no live numbers. */
export function bookFigures(book: Book): string {
  if (book.error !== null || book.equity === null) return "";
  const pnl = toNumber(book.pnl);
  const pct = toNumber(book.pnlPct);
  const day =
    pnl === null ? "" : ` · day ${signedMoney(pnl)}${pct === null ? "" : ` (${signedPct(pct)})`}`;
  return `${money(book.equity)}${day}`;
}
