// What was half typed or picked comes back on a fresh mount, only for the request it was typed
// for, and goes once that request is answered or gone. (Typing itself is a browser check.)
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { Question } from "../../src/api";
import { keep, keptValue } from "../../src/kept";
import { AnswerControls } from "../../src/needsyou/answer/AnswerControls";
import { setData } from "../../src/needsyou/feed/feedStore";
import { QuestionDialog } from "../../src/questions/dialog/QuestionDialog";
import { StoreProvider } from "../../src/state";

const noop = () => {};
const typed = (about: string) =>
  renderToStaticMarkup(
    <AnswerControls
      refName="W1"
      about={about}
      ask={{ type: "text", options: [], canDecline: false }}
      isPending={false}
      onAnswer={noop}
      onDone={noop}
    />,
  );

const ASKED = {
  question: "Which?",
  header: "Which",
  options: [
    { label: "This", description: "" },
    { label: "That", description: "" },
  ],
  multiSelect: false,
  recommended: null,
};
const dialog = (text: string) => {
  const question: Question = {
    id: "q1",
    agent: "main",
    asker: "Main",
    route: "console",
    repo: "Signal",
    room: null,
    at: 0,
    questions: [{ ...ASKED, question: text }],
  };
  return renderToStaticMarkup(
    <StoreProvider loginKey={null}>
      <QuestionDialog
        question={question}
        total={1}
        isOpen
        isStale={false}
        isPhone={false}
        now={0}
        agentName="Main"
        onShowAgent={noop}
      />
    </StoreProvider>,
  );
};

describe("kept answers", () => {
  it("shows a half-typed answer again, but not once the request has changed", () => {
    keep("answer:W1", "text first words", "half typed");
    expect(typed("first words")).toContain('value="half typed"');
    expect(typed("new words")).toContain('value=""');
  });

  it("shows a question's picks and Other text again, but not for changed questions", () => {
    const picks = [{ chosen: [], isOther: true, otherText: "neither of them" }];
    keep("picks:q1", JSON.stringify([ASKED]), picks);
    expect(dialog(ASKED.question)).toContain("neither of them");
    expect(dialog("Which one now?")).not.toContain("neither of them");
  });

  it.each([
    ["gone from a whole list", 0, undefined],
    ["missing from a cut list", 3, "half typed"],
  ])("an answer %s", (_, more, left) => {
    keep("answer:W2", "a", "half typed");
    keep("answer:jh-2", "a", "a job answer");
    setData({ items: [], count: more, more, snoozed: { count: 0, nextUntil: null } });
    expect(keptValue("answer:W2", "a")).toBe(left);
    expect(keptValue("answer:jh-2", "a")).toBe("a job answer");
  });
});
