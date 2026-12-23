// The Needs you parsers: a bad row or ask reads as empty, never crashes the page.
import { describe, expect, it } from "vitest";
import { parseAnswerReply, parseNeedsYou } from "../../../src/api/needsyou/parse";

const row = (extra: Record<string, unknown>) => ({ seq: 1, ref: "W1", title: "Hi", ...extra });

describe("parseNeedsYou", () => {
  it.each([
    [
      "a good row",
      row({ ask: { type: "yes_no" } }),
      { ref: "W1", ask: { type: "yes_no", options: [], canDecline: false } },
    ],
    [
      "a long_text that declines",
      row({ ask: { type: "long_text", decline: true } }),
      { ask: { type: "long_text", options: [], canDecline: true } },
    ],
    ["a date", row({ ask: { type: "date" } }), { ask: { type: "date", canDecline: false } }],
    [
      "decline on done is ignored",
      row({ ask: { type: "done", decline: true } }),
      { ask: { canDecline: false } },
    ],
    ["no ref", row({ ref: undefined }), null],
    ["unknown ask type", row({ ask: { type: "dance" } }), { ref: "W1", ask: null }],
    [
      "a one-option choice",
      row({ ask: { type: "choice", options: ["A"] } }),
      { ref: "W1", ask: null },
    ],
    [
      "non-string options dropped",
      row({ ask: { type: "choice", options: ["A", 5, "B"] } }),
      { ref: "W1", ask: { type: "choice", options: ["A", "B"] } },
    ],
  ])("%s", (_name, raw, expected) => {
    const items = parseNeedsYou({ items: [raw], count: 1 }).items;
    if (expected === null) expect(items).toEqual([]);
    else expect(items[0]).toMatchObject(expected);
  });
});

describe("parseAnswerReply", () => {
  it("reads a known outcome and throws on an unknown one", () => {
    const good = { ref: "W1", outcome: "agent_gone", agent: "mgr", queued: false, note_ref: "H9" };
    expect(parseAnswerReply(good)).toMatchObject({ outcome: "agent_gone", noteRef: "H9" });
    expect(parseAnswerReply({ ...good, outcome: "applied" }).outcome).toBe("applied");
    expect(() => parseAnswerReply({ ...good, outcome: "lost" })).toThrow("unexpected reply");
  });
});
