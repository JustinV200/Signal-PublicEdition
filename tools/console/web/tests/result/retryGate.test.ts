// The retry gate: a flagged retry (a load over a drawing) asks first and runs
// only on yes; an unflagged one runs at once.
import { describe, expect, it, vi } from "vitest";
import type { BoardState } from "../../src/api";
import { answerRetry, startRetry } from "../../src/result/retryGate";
import { NO_FACTS } from "../state/serverFixture";

const drawing: BoardState = { saves: [], view: "items", itemCount: 3, online: true, ...NO_FACTS };
const load = { action: "board.load" as const, args: { name: "lecture" } };

describe("retry gate", () => {
  it("runs an unflagged retry at once, without asking", () => {
    const run = vi.fn();
    expect(startRetry({ action: "board.realign" }, drawing, run)).toBeNull();
    expect(run).toHaveBeenCalledTimes(1);
  });

  it.each([
    [true, 1],
    [false, 0],
  ])("a flagged retry asks first and, on yes=%s, runs %i times", (yes, runs) => {
    const run = vi.fn();
    expect(startRetry(load, drawing, run)).toContain("Replace what is on the projector");
    expect(run).not.toHaveBeenCalled();
    answerRetry(load, yes, run);
    expect(run).toHaveBeenCalledTimes(runs);
  });
});
