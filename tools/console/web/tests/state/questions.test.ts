// The questions slice through the reducer: one entry per id (the live view
// replays them), a question resolved elsewhere leaves with a Note in the asker's
// conversation, an answer sent from this page writes none, a stale answer waits
// for Close, and hidden resets when the queue empties.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parseServerEvent } from "../../src/api/parse";
import { initialState, isRowFor, openQuestions, reduce, roomText } from "../../src/state";
import type { AppState, StoreAction } from "../../src/state";

const NOW = 1_000;
const AT = "2026-12-15T14:05:00.000+00:00";
const AT_MS = Date.parse(AT);
const LONG_QUESTION =
  "Which résumé should go with the Northwind application, the base one or the data one?";

function ask(id: string, agent: string, header = "Résumé", at = AT, extra = {}): StoreAction {
  const data = {
    id,
    agent,
    at,
    ...extra,
    questions: [{ question: LONG_QUESTION, header }],
  };
  return event("question", data);
}

function event(name: string, data: unknown): StoreAction {
  const parsed = parseServerEvent(name, JSON.stringify(data));
  if (!parsed) throw new Error(`unknown event ${name}`);
  return { type: "server", event: parsed, now: NOW };
}

const resolved = (id: string, outcome: string) =>
  event("question_resolved", { questionId: id, agent: "mgr-1", outcome });
const run = (actions: StoreAction[], from: AppState = initialState) => actions.reduce(reduce, from);
const ids = (state: AppState) => state.questions.waiting.map((question) => question.id);
const notes = (state: AppState) => state.messages.filter((row) => row.kind === "note");

describe("questions slice", () => {
  it("keeps one entry per question id across replays, oldest first", () => {
    const state = run([ask("q-1", "mgr-1"), ask("q-2", "main-1"), ask("q-1", "mgr-1")]);
    expect(ids(state)).toEqual(["q-1", "q-2"]);
    // A question past the daemon's timeout is hidden even when its resolved event was missed.
    expect(openQuestions(state.questions, AT_MS + 1000)).toHaveLength(2);
    expect(openQuestions(state.questions, AT_MS + 931_000)).toHaveLength(0);
  });

  it.each([
    ["answered", "Résumé", "Question answered elsewhere: Résumé"],
    ["skipped", "Résumé", "Question skipped elsewhere: Résumé"],
    ["timed_out", "Résumé", "Question skipped by itself after 15 minutes: Résumé"],
    ["cancelled", "", `Question ended before an answer: ${LONG_QUESTION.slice(0, 59)}…`],
  ])(
    "a question %s elsewhere leaves with a Note in the asker's conversation",
    (outcome, header, text) => {
      const state = run([ask("q-1", "mgr-1", header), resolved("q-1", outcome)]);
      expect(state.questions.waiting).toEqual([]);
      expect(notes(state)).toMatchObject([{ agent: "mgr-1", text }]);
    },
  );

  it("a room question's Note goes to Main's conversation, marked and then cut", () => {
    // The id the room's sender uses is no agent in the tree. The emoji sits on the cut.
    const header = `Tests\u202E\n${"a".repeat(37)}\u{1F600} tail`;
    const room = { room: "c0de" };
    const state = run([ask("q-1", "room-c0de0000", header, AT, room), resolved("q-1", "answered")]);
    const [note] = notes(state);
    expect(isRowFor(note, "main-1", null)).toBe(true);
    const name = `Tests<U+202E><U+000A>${"a".repeat(37)}…`;
    expect(note).toMatchObject({
      text: `The room agent's question answered elsewhere\nQuestion: ${name}`,
    });
  });

  /** Arrives in this order; a `room-` id is a room's question. */
  const arrive = (id: string) =>
    ask(id, id, "H", AT, id.startsWith("room") ? { room: "c0de" } : {});
  const shownIds = (state: AppState, now = AT_MS) =>
    openQuestions(state.questions, now).map((question) => question.id);

  it.each([
    [
      ["room-1", "own-1"],
      ["own-1", "room-1"],
    ],
    [
      ["own-1", "room-1"],
      ["own-1", "room-1"],
    ],
    [
      ["room-1", "room-2", "own-1", "own-2"],
      ["own-1", "own-2", "room-1", "room-2"],
    ],
  ])("arriving as %j, they are answered as %j", (arrivals, order) => {
    expect(shownIds(run(arrivals.map(arrive)))).toEqual(order);
  });

  it("brings up the next in order when one is hidden, answered or times out", () => {
    const later = "2026-12-15T14:10:00.000+00:00";
    const state = run([arrive("room-1"), arrive("own-1"), ask("own-2", "own-2", "H", later)]);
    const hidden = run([{ type: "questionsHidden", isHidden: true }], state);
    expect(shownIds(hidden)).toEqual(["own-1", "own-2", "room-1"]);
    const answered = run([{ type: "questionClosed", id: "own-1" }], state);
    expect(shownIds(answered)).toEqual(["own-2", "room-1"]);
    // Past the 930 s of the two that came at AT.
    expect(shownIds(state, AT_MS + 931_000)).toEqual(["own-2"]);
  });

  it.each([
    ["\u202E".repeat(10), `${"<U+202E>".repeat(7)}…`],
    [`${"a".repeat(50)}\r`, `${"a".repeat(50)}…`],
  ])("never cuts a mark in half (%j)", (text, shown) => {
    expect(roomText(text, 59)).toBe(shown);
  });

  it("keeps a Note's lines apart on the phone too", () => {
    const css = readFileSync(
      new URL("../../src/mobile/chat/chat.module.css", import.meta.url),
      "utf-8",
    );
    expect(/\n\.note \{[^}]*white-space: pre-wrap;/.test(css)).toBe(true);
  });

  it("an answer sent here closes it without a Note", () => {
    const sent = run([
      ask("q-1", "mgr-1"),
      { type: "questionSending", id: "q-1", isSending: true },
      resolved("q-1", "answered"),
    ]);
    expect(ids(sent)).toEqual([]);
    expect(notes(sent)).toEqual([]);
    const closed = run([ask("q-2", "mgr-1"), { type: "questionClosed", id: "q-2" }]);
    expect(ids(closed)).toEqual([]);
  });

  it("a stale answer keeps the question until Close, with no Note after", () => {
    const stale = run([ask("q-1", "mgr-1"), { type: "questionStale", id: "q-1" }]);
    expect(ids(stale)).toEqual(["q-1"]);
    expect(stale.questions.staleIds).toEqual(["q-1"]);
    expect(notes(run([resolved("q-1", "timed_out")], stale))).toEqual([]);
    expect(ids(run([{ type: "questionClosed", id: "q-1" }], stale))).toEqual([]);
  });

  it("hidden stays hidden for a new question and resets when the queue empties", () => {
    const hidden = run([ask("q-1", "mgr-1"), { type: "questionsHidden", isHidden: true }]);
    expect(run([ask("q-2", "mgr-1")], hidden).questions.isHidden).toBe(true);
    expect(run([resolved("q-1", "answered")], hidden).questions.isHidden).toBe(false);
  });
});
