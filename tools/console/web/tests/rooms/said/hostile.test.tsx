// Other people's words never pass for someone else or for Signal (U42 plan 4.1): hostile texts
// through every way text is drawn, and hostile names in every line that names a person.
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { RoomMessage } from "../../../src/api/rooms";
import { newFormatBudget, NoteLine, SaidName, SaidRun } from "../../../src/rooms/said";
import {
  ACTIVE,
  BASE,
  consoleLines,
  HOSTILE_NAMES,
  HOSTILE_TEXTS,
  NOW,
  WHO_BOX,
  without,
  WORDS_BOX,
} from "./hostile";

/** Static markup can't press `Show the rest`, so the test says whether folds are open. */
const folds = vi.hoisted(() => ({ isOpen: false }));
vi.mock("../../../src/rooms/said/FoldButton", async (original) => ({
  ...(await original<object>()),
  useFold: () => [folds.isOpen, () => {}],
}));

const run = (message: RoomMessage, about: RoomMessage | null = null) =>
  renderToStaticMarkup(
    createElement(SaidRun, {
      messages: [message],
      about,
      you: "key-me",
      yourLabels: ["alex"],
      now: NOW,
      budget: newFormatBudget(),
    }),
  );

/** Every way a member's string reaches the screen. `mark` is in the string and nowhere else. */
const DRAWN: Record<string, (text: string) => string> = {
  message: (text) => run({ ...BASE, text }),
  "your own message": (text) => run({ ...BASE, mine: true, author: "key-me", text }),
  reply: (text) => run({ ...BASE, kind: "reply", text }),
  question: (text) =>
    run({
      ...BASE,
      kind: "question",
      text: null,
      questions: [
        {
          question: text,
          header: text,
          options: [{ label: text, description: text }],
          multi: true,
          recommended: text,
        },
      ],
    }),
  answer: (text) => run({ ...BASE, kind: "answer", text: null, answers: { "1": text, "2": text } }),
};

const MARK = "zqmark";

describe("hostile text", () => {
  it.each(Object.entries(DRAWN))("stays in its box, inert, as a %s", (_, draw) => {
    for (const isOpen of [false, true]) {
      folds.isOpen = isOpen;
      for (const hostile of HOSTILE_TEXTS) {
        const markup = draw(`${MARK} ${hostile}`);
        const outside = without(markup, WORDS_BOX);
        expect(outside, hostile).not.toContain(MARK);
        expect(outside, hostile).not.toContain("evil.example");
        expect(markup, hostile).not.toMatch(ACTIVE);
        expect(markup, hostile).not.toMatch(/[\u202E\u200B\u3164]|class="sr-only/);
        expect(markup, hostile).toContain(MARK);
        // The only buttons are the console's own fold.
        for (const [button] of markup.matchAll(/<button[^>]*>.*?<\/button>/g)) {
          expect(button, hostile).toMatch(/>Show (the rest \([^)]*\)|less)</);
        }
      }
    }
    folds.isOpen = false;
  });
});

const KINDS = ["chat", "ask", "reply", "request", "help", "question", "answer"] as const;
const NOTES = ["compact", "clear", "stop", "skip", "answer"] as const;
/** How a head line may start: the console's own words, or a key. */
const LINE_START =
  /^(You|Your answer|Asked by|Room agent ·|asked by|Request to|Answer to|Answer from|Question from|for |5B0D E4A8)/;

/** Every line that names a person, for someone called `name`. */
function named(name: string): string[] {
  const who = { key: "key-sam", name, keyShort: "5B0D E4A8", keyFull: "" };
  const message = { ...BASE, authorName: name, asker: who };
  return [
    renderToStaticMarkup(createElement(SaidName, { who })),
    ...KINDS.map((kind) => run({ ...message, kind, answers: { "1": "yes" } })),
    ...NOTES.map((kind) =>
      renderToStaticMarkup(createElement(NoteLine, { message: { ...message, kind }, now: NOW })),
    ),
  ];
}

describe("hostile names", () => {
  it.each(HOSTILE_NAMES)("comes only after its own key: %s", (name) => {
    const plain = named("Kim");
    named(name).forEach((markup, i) => {
      const boxes = markup.match(/<span class="[^"]*_who_[^"]*"><code[^>]*>[^<]*<\/code>/g) ?? [];
      expect(boxes.length).toBeGreaterThan(0);
      for (const box of boxes) expect(box).toMatch(/>5B0D E4A8<\/code>$/);
      // With the boxes gone, what is left is the same whatever the name is.
      expect(without(markup, WHO_BOX)).toBe(without(plain[i], WHO_BOX));
      for (const line of consoleLines(markup)) expect(line).toMatch(LINE_START);
    });
  });

  it("says key unknown, never a name in the key's place", () => {
    const who = { key: "k", name: "4F20 AA11 Ali", keyShort: "", keyFull: "" };
    const markup = renderToStaticMarkup(createElement(SaidName, { who }));
    expect(markup).toMatch(/<code>key unknown<\/code><bdi/);
  });
});
