// Which question is open on the phone over sequences of events, through the real reducer: a
// room's is never open without its own Show, and a Show opens it. Approvals play no part.
import { describe, expect, it } from "vitest";
import { parseServerEvent } from "../../src/api/parse";
import { isStripOnly } from "../../src/questions/sheetRule";
import { initialState, openQuestions, reduce } from "../../src/state";
import type { AppState, StoreAction } from "../../src/state";

const AT = Date.parse("2026-12-15T14:00:00.000+00:00");
/** Past the daemon's timeout of a question that came at AT, not of one that came LATE. */
const AFTER_TIMEOUT = AT + 931_000;
const LATE = AT + 600_000;

/** `verb id`: an `r` id is a room's question, an `o` id the owner's own. */
function action(verb: string, id: string): StoreAction {
  if (verb === "hide") return { type: "questionsHidden", isHidden: true };
  if (verb === "show") return { type: "questionsHidden", isHidden: false, id };
  const room = id.startsWith("r") ? { room: "c0de" } : {};
  const events: Record<string, [string, object]> = {
    // r1 and o1 come first and time out first.
    ask: ["question", { id, ...room, at: new Date(id.endsWith("1") ? AT : LATE).toISOString() }],
    answer: ["question_resolved", { questionId: id }],
    approval: ["approval", { id, agent: "mgr-1" }],
    allow: ["approval_resolved", { id: `r-${id}`, approvalId: id }],
  };
  const [name, data] = events[verb];
  const body = { questions: [{ question: "Q?" }], ...data };
  return { type: "server", event: parseServerEvent(name, JSON.stringify(body))!, now: AT };
}

/** The id open after each step (null: a strip or nothing), checking the rule at every one. */
function openAfter(steps: string[]): (string | null)[] {
  let state: AppState = initialState;
  let now = AT;
  const released = new Set<string>();
  return steps.map((step) => {
    const [verb, id = ""] = step.split(" ");
    if (verb === "wait") now = AFTER_TIMEOUT;
    else state = reduce(state, action(verb, id));
    if (verb === "show") released.add(id);
    if (verb === "hide") released.clear();
    const { isHidden, shownIds } = state.questions;
    const first = openQuestions(state.questions, now)[0];
    const isStrip = isStripOnly(first, { isPhone: true, isHidden, shownIds });
    const open = (!isStrip && first?.id) || null;
    if (open?.startsWith("r")) expect(released).toContain(open);
    return open;
  });
}

describe("a room question on the phone", () => {
  it.each<[string, string[], (string | null)[]]>([
    [
      "the next one after an answered one stays a strip",
      ["approval a1", "ask r1", "show r1", "answer r1", "ask r2"],
      [null, null, "r1", null, null],
    ],
    [
      "a Show for an own question releases no room's",
      ["approval a1", "ask o1", "hide", "show o1", "ask r1", "answer o1"],
      [null, "o1", null, "o1", "o1", null],
    ],
    [
      "one after a hidden one that timed out stays a strip",
      ["approval a1", "ask r1", "show r1", "hide", "wait", "ask r2"],
      [null, null, "r1", null, null, null],
    ],
    [
      "one behind an own question stays a strip after the approval",
      ["ask o1", "ask r1", "approval a1", "allow a1", "answer o1"],
      ["o1", "o1", "o1", "o1", null],
    ],
    [
      "an open sheet times out over an approval and the next stays a strip",
      ["ask r1", "show r1", "approval a1", "ask r2", "wait"],
      [null, "r1", "r1", "r1", null],
    ],
    [
      "Hide takes a Show back, past a later Show of an own question",
      ["ask r1", "show r1", "hide", "ask o1", "show o1", "answer o1"],
      [null, "r1", null, null, "o1", null],
    ],
    [
      "Show opens the one it names, and an own question still goes first",
      ["ask r1", "ask r2", "show r2", "show r1", "ask o2", "answer o2", "answer r1"],
      [null, null, "r2", "r1", "o2", "r1", "r2"],
    ],
  ])("%s", (_why, steps, expected) => {
    expect(openAfter(steps)).toEqual(expected);
  });
});
