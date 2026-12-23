// A position's reasoning: what the page parses from the daemon and the words it builds.
import { describe, expect, it } from "vitest";
import { parseTradingView, type Position } from "../../../../src/toolpages/desk/trading-desk/parse";
import {
  reasoningLine,
  reasoningNote,
  reasoningRows,
} from "../../../../src/toolpages/desk/trading-desk/reasoningWords";

const FULL = {
  reason_line: "Catalyst: Q3 beat · Why: momentum",
  catalyst: "Q3 beat",
  why: "momentum",
  risks: "gap fill fails",
  exit_plan: "trim at 195",
  sizing: "starter",
  rationale: "own words",
  priced_in: "partly",
  review_note: "fine",
  reasoning_by: "decider",
  horizon: "2 weeks",
  expected_gain_pct: 4.6,
  probability: 0.62,
  trade_source: "news",
};

const parsePosition = (extra: Record<string, unknown>): Position => {
  const view = parseTradingView({
    check: { words: "", fix: null, command: null },
    source: "daemon",
    books: [
      {
        name: "swing",
        positions: [{ symbol: "AAPL", qty: "10", stop: "185.00", target: "198.00", ...extra }],
      },
    ],
  });
  return view!.books[0].positions[0];
};
const book = { name: "swing", preset: "balanced" };

describe("position reasoning", () => {
  it("parses reasoning only when the daemon sends it", () => {
    expect(parsePosition({}).reasoning).toBeNull();
    expect(parsePosition(FULL).reasoning).toMatchObject({
      line: FULL.reason_line,
      exitPlan: "trim at 195",
      by: "decider",
      probability: 0.62,
      tradeSource: "news",
    });
    expect(parsePosition({ ...FULL, reasoning_by: "" }).reasoning?.by).toBe("none");
  });

  it.each([
    ["decider", {}, null, null, "momentum Expected gain 4.6% at 62% odds over 2 weeks.", "fine"],
    [
      "summarised",
      { reasoning_by: "summarised" },
      "summarised later",
      "summarised later from",
      "momentum Expected gain 4.6% at 62% odds over 2 weeks.",
      "fine",
    ],
    [
      "empty",
      { reasoning_by: "", catalyst: "", why: "", expected_gain_pct: null, review_note: "" },
      null,
      "predates",
      "not stated",
      "not recorded for this trade",
    ],
  ])("words for %s fields", (_name, extra, label, note, thesis, verdict) => {
    const position = parsePosition({ ...FULL, ...extra });
    const reasoning = position.reasoning!;
    const rows = Object.fromEntries(
      reasoningRows(position, reasoning, book).map((row) => [row.label, row.text]),
    );
    expect(reasoningLine(reasoning).label).toBe(label);
    expect(reasoningNote(reasoning)).toEqual(note === null ? null : expect.stringContaining(note));
    expect(rows.Thesis).toBe(thesis);
    expect(rows["Reviewer's verdict"]).toBe(verdict);
  });
});
