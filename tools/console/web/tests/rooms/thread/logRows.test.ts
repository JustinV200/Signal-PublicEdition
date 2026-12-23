// A thread's messages as rows: who shares a head, where `Seen by` and the unread line go, what an
// answer says, and that no time, however false, drops, doubles or moves a message.
import { describe, expect, it } from "vitest";
import type { MessageKind, RoomMessage } from "../../../src/api/rooms";
import { logRows } from "../../../src/rooms/thread/rows/logRows";
import type { LogRow, RowOptions } from "../../../src/rooms/thread/rows/logRows";
import { unreadDivider } from "../../../src/rooms/thread/rows/unreadDivider";

const clock = (minutes: number) => `2026-12-21T14:${String(minutes).padStart(2, "0")}:00.000Z`;

function said(hash: string, over: Partial<RoomMessage> = {}): RoomMessage {
  return {
    hash,
    author: "sam",
    mine: false,
    at: clock(0),
    placedAt: null,
    kind: "chat",
    text: "hi",
    ask: null,
    question: null,
    answers: null,
    ...over,
  } as RoomMessage;
}

const NONE: RowOptions = { divider: null, memberKeys: null, you: "you" };

/** A row in short: its kind and its hashes, and what an answer's row knows. */
function short(row: LogRow): string {
  if (row.kind === "divider") return row.words;
  if (row.kind === "seen") return row.isEveryone ? "everyone" : "seen";
  const list = row.kind === "note" ? [row.message] : row.messages;
  const late = row.kind === "run" && row.isLate ? " late" : "";
  const lost = row.kind === "run" && row.about === null && list[0].kind === "answer" ? " lost" : "";
  return `${row.kind} ${list.map((one) => one.hash).join("")}${late}${lost}`;
}

const rows = (messages: RoomMessage[], options = NONE, seen: string[][] = []) =>
  logRows(
    {
      messages,
      seen: seen.map(([hash, ...keys]) => ({
        hash,
        readers: keys.map((key) => ({ key, name: key, keyShort: key, keyFull: "" })),
      })),
    },
    options,
  ).map(short);

describe("logRows", () => {
  it.each<[string, RoomMessage[], string[]]>([
    [
      "one author and kind within five minutes of the first",
      [said("a"), said("b", { at: clock(5) }), said("c", { at: clock(6) })],
      ["run ab", "run c"],
    ],
    [
      "another author, kind, a note, or a placed time",
      [
        said("a"),
        said("b", { author: "jo" }),
        said("c", { author: "jo", kind: "ask" }),
        said("d", { author: "jo", kind: "compact", text: null }),
        said("e", { author: "jo", kind: "ask" }),
        said("f", { author: "jo", kind: "ask", placedAt: clock(0) }),
      ],
      ["run a", "run b", "run c", "note d", "run e", "run f"],
    ],
    [
      "unknown kinds in a row",
      [
        said("a", { kind: "unknown", text: null }),
        said("b", { kind: "unknown", text: null, author: "jo" }),
        said("c", { kind: "unknown", text: null }),
      ],
      ["unknown abc"],
    ],
  ])("groups %s", (_name, messages, expected) => {
    expect(rows(messages)).toEqual(expected);
  });

  const question = said("q", { kind: "question", text: null });
  const answer = (hash: string, answers: RoomMessage["answers"]) =>
    said(hash, { kind: "answer", question: "q", answers, text: null });
  const skip = said("s", { kind: "skip", question: "q", text: null });
  const text = { 1: "main" };

  it.each<[string, RoomMessage[], string[]]>([
    ["an answer alone", [question, answer("a", text)], ["run q", "run a"]],
    [
      "an answer before its skip",
      [question, answer("a", text), skip],
      ["run q", "run a late", "note s"],
    ],
    [
      "an answer after its skip",
      [question, skip, answer("a", text)],
      ["run q", "note s", "run a late"],
    ],
    ["no answer", [question, answer("a", null)], ["run q", "note a"]],
    [
      "no answer, then a skip that says it",
      [question, answer("a", null), skip],
      ["run q", "note s"],
    ],
    ["a question not held", [answer("a", text)], ["run a lost"]],
  ])("shows %s", (_name, messages, expected) => {
    expect(rows(messages)).toEqual(expected);
  });

  it.each<[string, string[] | null, string[][], string]>([
    [
      "every other member read it or further",
      ["you", "sam", "jo", "al"],
      [
        ["a", "jo"],
        ["b", "al"],
      ],
      "everyone",
    ],
    ["one hasn't", ["you", "sam", "jo", "al"], [["a", "jo", "gone"]], "seen"],
    ["members aren't known", null, [["a", "jo", "al"]], "seen"],
    ["there is only one other", ["you", "sam", "jo"], [["a", "jo"]], "seen"],
  ])("says who saw it when %s", (_name, memberKeys, seen, expected) => {
    const messages = [said("a"), said("b", { author: "you" })];
    expect(rows(messages, { ...NONE, memberKeys }, seen)[1]).toBe(expected);
  });

  it.each<[number | null, boolean, [string, string] | null]>([
    [2, false, ["c", "2 new"]],
    [9, false, ["a", "3 new"]],
    [9, true, ["a", "9 new, from further up"]],
    [null, false, null],
  ])("puts the unread line for %s unread (more behind: %s)", (unread, hasMore, expected) => {
    const messages = [
      said("a"),
      said("b", { mine: true }),
      said("c"),
      said("d", { kind: "compact", text: null }),
      said("e"),
    ];
    const found = unreadDivider(messages, unread, hasMore);
    expect(found && [found.before, found.words]).toEqual(expected);
  });

  it("holds every message once, in the server's order, whatever the times say (100 seeds)", () => {
    const KINDS: MessageKind[] = ["chat", "ask", "reply", "compact", "clear", "request", "help"];
    KINDS.push("stop", "question", "answer", "skip", "unknown");
    const TIMES = [clock(0), clock(3), clock(59), "9999-12-31T23:59:59.000Z", ""];
    for (let seed = 1; seed <= 100; seed += 1) {
      let state = seed;
      const pick = <T>(list: readonly T[]) => {
        state = (state * 48271) % 2147483647;
        return list[state % list.length];
      };
      const messages = Array.from({ length: 30 }, (_, n) =>
        said(`h${n};`, {
          kind: pick(KINDS),
          author: pick(["sam", "jo"]),
          at: pick(TIMES),
          placedAt: pick([null, null, clock(1)]),
          question: pick([null, "h1;", "h2;"]),
          answers: pick([null, { 1: "x" }]),
        }),
      );
      const skips = messages.filter((one) => one.kind === "skip").map((one) => one.question);
      const expected = messages.filter(
        (one) =>
          !(
            one.kind === "answer" &&
            one.answers === null &&
            one.question &&
            skips.includes(one.question)
          ),
      );
      const seen = [[pick(messages).hash, "jo"]];
      const drawn = logRows(
        { messages, seen: seen.map(([hash]) => ({ hash, readers: [] })) },
        { ...NONE, divider: { before: pick(messages).hash, words: "1 new" } },
      ).flatMap((row) =>
        row.kind === "note" ? [row.message] : "messages" in row ? row.messages : [],
      );
      expect(drawn, `seed ${seed}`).toEqual(expected);
    }
  });
});
