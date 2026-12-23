// The Job hunt page's questions: the boundary parser, the words, and a card that renders job-site
// text (a question with markup, a company with a tag) as text with its `outside text` tag.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { QuestionCard } from "../../../../src/toolpages/desk/jobhunt/questions/QuestionCard";
import {
  parseConflict,
  parseQuestions,
} from "../../../../src/toolpages/desk/jobhunt/questions/parseQuestions";
import type {
  AppRef,
  QuestionsView,
} from "../../../../src/toolpages/desk/jobhunt/questions/parseQuestions";
import {
  answerResultWords,
  askedByWords,
  retryWords,
  skipResultWords,
  unregisteredWords,
} from "../../../../src/toolpages/desk/jobhunt/questions/questionsWords";

const NOW = new Date(2026, 11, 15, 10, 0).getTime();
const app = (company: string, title = "Engineer"): AppRef => ({
  url: `https://x/${company}`,
  company,
  title,
});
const view = (extra: Partial<QuestionsView> = {}): QuestionsView => ({
  questions: [],
  retry: [app("Globex"), app("Initech")],
  unregistered: 0,
  nextRun: "2026-12-16T09:00:00",
  task: "on",
  paused: false,
  ...extra,
});
const wire = (extra: Record<string, unknown> = {}) => ({
  questions: [
    {
      id: "q-0000000001",
      text: "Why us?",
      kind: "choice",
      options: ["A", "B"],
      form_options: [],
      asked: [{ url: "https://x/1", company: "Globex", title: "FDE", at: "2026-12-14T09:00:00" }],
    },
  ],
  retry: [],
  unregistered: 3,
  next_run: "2026-12-16T09:00:00",
  task: "on",
  paused: false,
  ...extra,
});

describe("parseQuestions", () => {
  // What each payload reads as: the first question's options, its kind, null or the unavailable shape.
  const first = (raw: unknown) => {
    const read = parseQuestions(raw);
    return read?.available ? read.view.questions[0] : read;
  };

  it.each([
    ["a full payload", wire(), { kind: "choice", options: ["A", "B"] }],
    [
      "a one-option choice reads as text",
      wire({ questions: [{ ...wire().questions[0], options: ["A"] }] }),
      { kind: "text", options: [] },
    ],
    ["missing keys", { questions: [] }, null],
    ["unavailable", { available: false, words: "no CLI" }, { available: false, words: "no CLI" }],
  ])("%s", (_name, raw, expected) => {
    const got = first(raw);
    if (expected === null) expect(got).toBeNull();
    else expect(got).toMatchObject(expected);
  });

  it("reads a 409 body's two lines", () => {
    expect(parseConflict({ conflict: { id: "q-1", old: "- old", new: "- new" } })).toEqual({
      old: "- old",
      new: "- new",
    });
    expect(parseConflict({ error: "x" })).toBeNull();
  });
});

describe("questionsWords", () => {
  it.each([
    [view(), "2 applications will retry on the next run, Wed 09:00: Globex and Initech"],
    [
      view({ nextRun: null, paused: true }),
      "2 applications will retry when runs start again (no run planned: paused): Globex and Initech",
    ],
    [
      view({ nextRun: null, task: "missing" }),
      "2 applications will retry when runs start again (no run planned: no scheduled task: register it with Run setup again): Globex and Initech",
    ],
  ])("retry words %#", (given, text) => {
    expect(retryWords(given, NOW)).toBe(text);
  });

  it("words who asked for 1, 2 and 5 applications", () => {
    const five = ["a", "b", "c", "d", "e"].map((name) => app(name));
    expect(askedByWords(five.slice(0, 1), 3)).toMatchObject({ head: "Asked by", moreWords: null });
    expect(askedByWords(five.slice(0, 2), 3).head).toBe("Asked by 2 applications");
    const many = askedByWords(five, 3);
    expect(many.visible).toHaveLength(3);
    expect(many.moreWords).toBe("Show 2 more");
  });

  it.each([
    [
      { changed: true, retry: [app("Globex"), app("Initech")] },
      'Saved to profile.md: "yes". Globex and Initech will retry on the next run, Wed 09:00.',
    ],
    [
      { changed: true, retry: [] },
      'Saved to profile.md: "yes". Those applications still wait on other questions.',
    ],
    [{ changed: false, retry: [] }, "Already in profile.md."],
  ])("answer result %#", (result, text) => {
    expect(answerResultWords(result, "yes", view(), NOW).text).toBe(text);
  });

  it("words a skip and the older rows", () => {
    expect(skipResultWords(app("Initech", "Software Engineer")).text).toBe(
      "Skipped Initech — Software Engineer. Runs won't retry it.",
    );
    expect(unregisteredWords(0)).toBeNull();
    expect(unregisteredWords(3)).toBe(
      "3 older needs-info applications have no questions listed yet; the next run adds them.",
    );
  });
});

describe("QuestionCard", () => {
  it("shows job-site markup as text with the outside tag, a textarea and Decline", () => {
    const html = renderToStaticMarkup(
      <QuestionCard
        question={{
          id: "q-00000000a6",
          text: "Describe <b>your</b> ideal team",
          kind: "long_text",
          options: [],
          formOptions: [],
          asked: [app("A<script>")],
        }}
        onAnswer={async () => ({ kind: "ok" })}
        onSkip={async () => ({ kind: "ok" })}
        onReload={() => {}}
      />,
    );
    expect(html).toContain("Describe &lt;b&gt;your&lt;/b&gt; ideal team");
    expect(html).toContain("A&lt;script&gt;");
    expect(html).not.toContain("<script>");
    expect(html).toContain("outside text");
    expect(html).toContain("<textarea");
    expect(html).toContain("Decline to answer");
  });
});
