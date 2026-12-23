// The trading page's words: the tab, a book's tag, the summary line and signed money.
import { describe, expect, it } from "vitest";
import { money, signedMoney, signedPct } from "../../../../src/toolpages/desk/shared";
import { parseTradingView } from "../../../../src/toolpages/desk/trading-desk/parse";
import {
  allPausedOrHalted,
  bookStateLook,
  summaryParts,
  tradingTabWords,
} from "../../../../src/toolpages/desk/trading-desk/tradingWords";

const book = (name: string, extra: Record<string, unknown> = {}) => ({
  name,
  mode: "PAPER",
  preset: "balanced",
  paused: false,
  halted: false,
  equity: "10312.40",
  day_open_equity: "10000.00",
  pnl: "312.40",
  pnl_pct: "3.12",
  positions: [],
  ...extra,
});

const view = (books: unknown[], extra: Record<string, unknown> = {}) => {
  const parsed = parseTradingView({
    check: { words: "running, 2 books", fix: null, command: null, daemon: "up" },
    source: "daemon",
    usage_out: false,
    stale_sources: [],
    books,
    ...extra,
  });
  if (!parsed) throw new Error("view didn't parse");
  return parsed;
};

describe("tab words, tags and summary", () => {
  it.each([
    [
      "a halted book wins over paused",
      [book("a", { halted: true }), book("b", { paused: true })],
      {},
      "1 halted",
    ],
    ["paused", [book("a", { paused: true })], {}, "1 paused"],
    ["usage out", [book("a")], { usage_out: true }, "usage out"],
    [
      "the day's P&L percent",
      [book("a"), book("b", { pnl: "-52", pnl_pct: "-0.5" })],
      {},
      "+1.3% today",
    ],
    ["config source gives no words", [book("a", { halted: true })], { source: "config" }, ""],
  ])("tab: %s", (_, books, extra, words) => {
    expect(tradingTabWords(view(books, extra))).toBe(words);
  });

  it("looks: the five states", () => {
    const look = (extra: Record<string, unknown>, source: "daemon" | "config" = "daemon") =>
      bookStateLook(view([book("a", extra)]).books[0], source).word;
    expect(look({})).toBe("trading");
    expect(look({ paused: true })).toBe("paused");
    expect(look({ halted: true, paused: true })).toBe("halted");
    expect(look({ error: "boom" })).toBe("can't read the account");
    expect(look({}, "config")).toBe("from config");
  });

  it("summary: day P&L, a stale feed, usage out and the daemon down", () => {
    const up = summaryParts(view([book("a"), book("b")], { stale_sources: ["news", "earnings"] }));
    expect(up.main).toBe("daemon up · 2 books · day P&L +$624.80 (+3.12%)");
    expect(up.stale).toBe("stale news, earnings feed");
    expect(summaryParts(view([book("a")], { usage_out: true })).usageOut).toMatch(/^usage out · /);
    expect(summaryParts(view([book("a")], { source: "config" })).main).toBe(
      "1 book from config.toml · daemon down",
    );
    expect(
      allPausedOrHalted(view([book("a", { paused: true }), book("b", { halted: true })]).books),
    ).toBe(true);
    expect(allPausedOrHalted(view([book("a"), book("b", { halted: true })]).books)).toBe(false);
  });
});

describe("money words always carry a sign", () => {
  it.each([
    [() => signedMoney(-52), "-$52.00"],
    [() => signedMoney(0), "+$0.00"],
    [() => signedMoney(1234.5), "+$1,234.50"],
    [() => signedPct(3.12), "+3.12%"],
    [() => money("10312.4"), "$10,312.40"],
    [() => money("n/a"), "n/a"],
  ])("%#", (make, words) => {
    expect(make()).toBe(words);
  });
});
