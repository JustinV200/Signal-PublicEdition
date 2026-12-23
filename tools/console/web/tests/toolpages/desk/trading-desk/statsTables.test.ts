// The Advanced stats tables: sums by book and by source, and n/a until a trade is scored.
import { expect, it } from "vitest";
import {
  byBook,
  bySource,
  statsCells,
} from "../../../../src/toolpages/desk/trading-desk/statsTables";

const row = (book: string, source: string, scored: number, wins: number, pnlCents: number) => ({
  book,
  source,
  open: 1,
  closed: scored,
  scored,
  wins,
  pnlCents,
});

it("sums by book and by source, with n/a until a trade is scored", () => {
  const rows = [
    row("a", "news", 2, 1, 200),
    row("a", "big_move", 0, 0, 0),
    row("b", "news", 1, 1, 75),
  ];

  expect(byBook(rows).map((g) => [g.name, g.open, g.scored, g.pnlCents])).toEqual([
    ["a", 2, 2, 200],
    ["b", 1, 1, 75],
  ]);
  const sources = bySource(rows);
  expect(sources.map((g) => g.name)).toEqual(["news", "big_move"]);
  expect(statsCells(sources[0])).toEqual({
    winRate: "67% of 3",
    total: "+$2.75",
    average: "+$0.92",
  });
  expect(statsCells(sources[1])).toEqual({ winRate: "n/a", total: "n/a", average: "n/a" });
});
