// The dialog's pick logic: the recommended option starts picked, answers are
// keyed by question text (pick-any joined with commas, Other's typed text, one
// Answer needs every question answered) and the Answer button's words.
import { describe, expect, it } from "vitest";
import type { AskedQuestion } from "../../src/api";
import {
  answerButtonLabel,
  answersToSend,
  enterPick,
  startingPicks,
  answersOf,
  choose,
  chooseOther,
  initialPick,
  typeOther,
} from "../../src/questions/picks";
import type { Pick } from "../../src/questions/picks";

function asked(labels: string[], extra: Partial<AskedQuestion> = {}): AskedQuestion {
  return {
    question: `Q about ${labels[0]}?`,
    header: "",
    options: labels.map((label) => ({ label, description: "" })),
    multiSelect: false,
    recommended: null,
    ...extra,
  };
}

const none: Pick = { chosen: [], isOther: false, otherText: "" };

describe("picks", () => {
  it.each([
    ["Base", [0]],
    [null, []],
    ["Not an option", []],
  ])("starts on the recommended option (%s)", (recommended, chosen) => {
    expect(initialPick(asked(["Base", "Data"], { recommended })).chosen).toEqual(chosen);
  });

  const many = asked(["A", "B", "C"], { multiSelect: true });
  const one = asked(["Base résumé", "Data"]);
  it.each([
    ["one pick", one, choose(none, one, 0), "Base résumé"],
    [
      "any: two options and Other, in option order",
      many,
      typeOther(choose(choose(none, many, 2), many, 0), many, "typed"),
      "A, C, typed",
    ],
    ["Other is trimmed", one, typeOther(none, one, "  typed  "), "typed"],
    ["Other picked but blank", one, chooseOther(none, one), null],
  ])("builds the answer: %s", (_why, question, pick, answer) => {
    const answers = answersOf([question], [pick]);
    expect(answers && answers[question.question]).toBe(answer);
    if (answer === null) expect(answers).toBeNull();
  });

  it("needs every question answered", () => {
    expect(answersOf([one, asked(["Today"])], [choose(none, one, 0), none])).toBeNull();
  });

  it.each([
    ["a label", [one], [choose(none, one, 0)], "Base résumé"],
    [
      "a long label cut to 24",
      [asked(["x".repeat(30)])],
      [choose(none, asked(["x"]), 0)],
      `${"x".repeat(23)}…`,
    ],
    ["pick-any counts", [many], [choose(choose(none, many, 0), many, 1)], "2 picked"],
    ["Other's text", [one], [typeOther(none, one, "mine")], "mine"],
    [
      "two questions",
      [one, asked(["Today"])],
      [choose(none, one, 0), choose(none, one, 0)],
      "Base résumé; Today",
    ],
    ["nothing", [one], [none], null],
  ])("words the Answer button: %s", (_why, questions, picks, label) => {
    expect(answerButtonLabel(questions, picks)).toBe(label);
  });
});

describe("a room's question", () => {
  const one = asked(["Base", "Data"], { recommended: "Data" });

  it("starts empty, while an own ask of two starts on each recommendation", () => {
    const two = [one, { ...one, question: "Next?" }];
    expect(startingPicks(two, true)).toEqual([none, none]);
    expect(startingPicks(two, false).map((pick) => pick.chosen)).toEqual([[1], [1]]);
  });

  // Only the Answer button sends a room's answer.
  it.each([
    ["an option", 0, false, { ...none, chosen: [0] }, true],
    ["an option", 0, true, { ...none, chosen: [0] }, false],
    ["Other", "other" as const, false, { ...none, isOther: true }, true],
    ["Other", "other" as const, true, { ...none, isOther: true }, false],
    ["Other's field", null, false, none, true],
    ["Other's field", null, true, none, false],
  ])("Enter on %s (%s, room %s)", (_where, option, isFromRoom, pick, isSend) => {
    expect(enterPick(none, one, option, isFromRoom)).toEqual({ pick, isSend });
  });

  // A pick-any toggles on a click; Enter must not untick what is already picked.
  it.each([
    [false, true],
    [true, false],
  ])("Enter on a picked option keeps it (room %s)", (isFromRoom, isSend) => {
    const picked = { ...none, chosen: [0] };
    const many = { ...one, multiSelect: true };
    expect(enterPick(picked, many, 0, isFromRoom)).toEqual({ pick: picked, isSend });
  });

  it("is never sent when two of its questions read the same", () => {
    const two = [one, one];
    const picks = startingPicks(two, false);
    expect(answersToSend(two, picks, true)).toBeNull();
    expect(answersToSend(two, picks, false)).not.toBeNull();
  });
});
