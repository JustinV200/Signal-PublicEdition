// Every kind of message with hostile names and texts, mixed by fixed seeds: no member's word
// leaves its box or its name's box, and every head line starts with a console word or a key.
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { MessageKind, RoomMessage } from "../../../src/api/rooms";
import { newFormatBudget, NoteLine, SaidRun } from "../../../src/rooms/said";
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

const SEEDS = 200;
const RUN_KINDS: MessageKind[] = ["chat", "ask", "reply", "request", "help", "question", "answer"];
const NOTE_KINDS: MessageKind[] = ["compact", "clear", "stop", "skip", "answer"];
const TIMES = ["", "not a time", "2026-12-22T14:02:00", "9999-12-31T12:00:00"];
const LINE_START =
  /^(You|Asked by|Room agent ·|asked|asker unknown|Request to|Answer |Answered|Question from|for |5B0D E4A8|4F20 AA11|key unknown)/;

/** A seeded generator (mulberry32), so a failing seed replays. */
function random(seed: number) {
  let state = seed;
  return <T,>(from: readonly T[]): T => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return from[((((t ^ (t >>> 14)) >>> 0) / 4294967296) * from.length) | 0];
  };
}

type Pick = ReturnType<typeof random>;

// Short ones only: the long ones are hostile.test's, and slow 200 seeds down.
const TEXTS = HOSTILE_TEXTS.filter((text) => text.length < 500);
const word = (pick: Pick) => `zqtext ${pick(TEXTS)}`;

function someone(pick: Pick) {
  const [keyShort, key] = pick([
    ["5B0D E4A8", "key-sam"],
    ["4F20 AA11", "key-ali"],
    ["", "key-me"],
  ]);
  return { key, name: `zqname ${pick(HOSTILE_NAMES)}`, keyShort, keyFull: "" };
}

function message(pick: Pick, kind: MessageKind): RoomMessage {
  const author = someone(pick);
  const questions = [1, 2].slice(0, pick([1, 2])).map(() => ({
    question: word(pick),
    header: pick(["", word(pick)]),
    options: [{ label: word(pick), description: pick(["", word(pick)]) }],
    multi: pick([true, false]),
    recommended: null,
  }));
  return {
    ...BASE,
    kind,
    author: author.key,
    authorName: author.name,
    keyShort: author.keyShort,
    mine: author.key === "key-me",
    at: pick(TIMES),
    placedAt: pick([null, "2026-12-22T14:30:00"]),
    text: pick([null, word(pick)]),
    mentionsMe: pick([true, false]),
    asker: pick([null, someone(pick)]),
    questions,
    answers: pick<Record<string, string>>([
      { "1": word(pick) },
      { "2": word(pick), "1": word(pick) },
    ]),
  };
}

function draw(pick: Pick): string {
  if (pick([true, false, false])) {
    const note = message(pick, pick(NOTE_KINDS));
    return renderToStaticMarkup(createElement(NoteLine, { message: note, now: NOW }));
  }
  const kind = pick(RUN_KINDS);
  const first = message(pick, kind);
  const second = { ...message(pick, kind), hash: "h2" };
  return renderToStaticMarkup(
    createElement(SaidRun, {
      messages: pick([[first], [first, second]]),
      about: pick([null, message(pick, pick(["ask", "question"]))]),
      isLate: pick([true, false]),
      you: "key-me",
      yourLabels: ["alex"],
      now: NOW,
      budget: newFormatBudget(),
    }),
  );
}

describe("said, random", () => {
  it("keeps members' words and names in their boxes", () => {
    for (let seed = 1; seed <= SEEDS; seed++) {
      const markup = draw(random(seed));
      const outside = without(without(markup, WORDS_BOX), WHO_BOX);
      const failed = `seed ${seed}`;
      expect(outside, failed).not.toMatch(/zqtext|zqname|evil\.example/);
      expect(markup, failed).not.toMatch(ACTIVE);
      for (const line of consoleLines(markup)) expect(line, failed).toMatch(LINE_START);
    }
  });
});
