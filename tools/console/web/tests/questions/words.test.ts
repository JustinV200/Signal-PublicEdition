// The dialog's words: the time left before the daemon skips (rounded up, and
// "under a minute" at the end), and the hidden strip on the desk and the phone.
import { describe, expect, it } from "vitest";
import type { Question } from "../../src/api";
import { askerName, questionNeedWords, stripWords, timeLeftWords } from "../../src/questions/words";

const MIN = 60_000;
const AT = 1_000_000;
// The daemon skips 15 minutes after `at`.
const leftNow = (ms: number) => AT + 15 * MIN - ms;

describe("question words", () => {
  it.each([
    ["15 min left", 15 * MIN, "Skipped by itself in 15 min"],
    ["14 min 1 s left", 14 * MIN + 1000, "Skipped by itself in 15 min"],
    ["59 s left", 59_000, "Skipped by itself in under a minute"],
    ["past the timeout", -5000, "Skipped by itself in under a minute"],
  ])("words the time left: %s", (_why, left, words) => {
    expect(timeLeftWords(AT, leftNow(left))).toBe(words);
  });

  it("words the phone's Needs you row", () => {
    expect(questionNeedWords("Job applications", AT, leftNow(14 * MIN))).toBe(
      "Question from Job applications · 14 min left",
    );
  });

  it.each([
    [1, false, "1 question from Job applications waits"],
    [1, true, "1 question waits"],
    [2, false, "2 questions wait"],
    [2, true, "2 questions wait"],
  ])("words the strip for %i question(s), phone %s", (count, isPhone, words) => {
    expect(stripWords(count, "Job applications", isPhone, false)).toBe(words);
  });

  it.each([false, true])("names the room agent on the strip, phone %s", (isPhone) => {
    const question = {
      agent: "mgr-1",
      asker: "Website project",
      room: { name: "Website project" },
    };
    const asker = askerName(null, question as Question);
    expect(stripWords(1, asker, isPhone, true)).toBe("1 question from the room agent waits");
  });

  it("keeps an own agent that calls itself the room agent off the phone strip", () => {
    expect(stripWords(1, "the room agent", true, false)).toBe("1 question waits");
  });
});
