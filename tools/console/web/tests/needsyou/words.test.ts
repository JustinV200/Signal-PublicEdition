// The Needs you words: the result line for each outcome, bulk results and the snooze labels.
import { describe, expect, it } from "vitest";
import type { AnswerReply } from "../../src/api";
import { answerResultWords, bulkResultWords, snoozeLabel } from "../../src/needsyou/words";

const NOW = new Date(2026, 11, 15, 14, 0).getTime();
const reply = (extra: Partial<AnswerReply>): AnswerReply => ({
  ref: "W12",
  outcome: "sent",
  agent: "mgr-jobs",
  queued: false,
  noteRef: null,
  ...extra,
});

describe("answerResultWords", () => {
  it.each([
    [reply({}), "check", 'W12 answered "yes": sent to Job applications'],
    [
      reply({ queued: true }),
      "check",
      'W12 answered "yes": sent to Job applications; it reads it after its current turn',
    ],
    [
      reply({ outcome: "agent_gone", noteRef: "H9" }),
      "square",
      'W12 answered "yes": kept in the brief as H9, because the agent that asked isn\'t running',
    ],
    [
      reply({ outcome: "daemon_down", noteRef: "H9" }),
      "square",
      'W12 answered "yes": kept in the brief as H9, because the sessions daemon isn\'t running',
    ],
    [
      reply({ outcome: "no_agent", agent: null, noteRef: "H9" }),
      "square",
      'W12 answered "yes": kept in the brief as H9 for jobhunt to pick up',
    ],
    [
      reply({ outcome: "applied", agent: null }),
      "check",
      'W12 answered "yes": saved to profile.md for jobhunt\'s next run',
    ],
    [
      reply({ outcome: "agent_gone", noteRef: null }),
      "square",
      'W12 answered "yes": kept on W12 in the brief',
    ],
  ])("%j", (given, shape, text) => {
    expect(answerResultWords(given, "yes", "Job applications", "jobhunt")).toEqual({ shape, text });
  });

  it("cuts a long quoted answer", () => {
    const words = answerResultWords(reply({}), "x".repeat(80), "A", "").text;
    expect(words).toContain(`"${"x".repeat(60)}…"`);
  });
});

describe("bulkResultWords", () => {
  const bulk = (changed: string[], until: string | null = null) => ({
    op: "op-1",
    changed,
    skipped: [],
    until,
  });
  it.each([
    ["done", bulk(["W3", "W5"]), "Closed W3, W5"],
    ["done", bulk(["W1", "W2", "W3", "W4", "W5", "W6"]), "Closed 6 waits"],
    ["undo", bulk(["W1", "W2"]), "Reopened 2 waits"],
    ["snooze", bulk(["W4"], new Date(2026, 11, 15, 15, 0).toISOString()), "Snoozed W4 until 15:00"],
    ["done", bulk([]), "Nothing changed"],
  ] as const)("%s %j", (kind, given, text) => {
    expect(bulkResultWords(kind, given, NOW).text).toBe(text);
  });
});

describe("snoozeLabel", () => {
  it("names 8:00 as tomorrow only after 08:00", () => {
    const early = new Date(2026, 11, 15, 6, 0).getTime();
    expect(snoozeLabel("morning", early)).toBe("Until 8:00");
    expect(snoozeLabel("morning", NOW)).toBe("Until 8:00 tomorrow");
  });
});
