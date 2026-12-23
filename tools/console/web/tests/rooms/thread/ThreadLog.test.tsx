// What the log says when it can't show a thread as it is, and what is read aloud. A failed or
// partial read must never look like an empty thread.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { RoomMessage } from "../../../src/api/rooms";
import { announceWords } from "../../../src/rooms/thread/announce";
import type { ThreadView } from "../../../src/rooms/thread/data/threadStore";
import { NOT_READ } from "../../../src/rooms/thread/data/threadStore";
import { ThreadLog } from "../../../src/rooms/thread/ThreadLog";

vi.mock("../../../src/state", () => ({ useStore: () => ({ dispatch: () => {} }) }));

const message = (over: Partial<RoomMessage>) =>
  ({
    hash: "a",
    author: "sam",
    authorName: "Sam Reyes",
    keyShort: "5B0D E4A8",
    mine: false,
    at: "2026-12-21T14:00:00.000Z",
    placedAt: null,
    kind: "chat",
    text: "hello",
    runner: null,
    questions: null,
    answers: null,
    ...over,
  }) as RoomMessage;

const failed = { error: "down", fix: "", command: "", code: "" };

function draw(view: Partial<ThreadView>) {
  const handle = { view: { ...NOT_READ, ...view }, refresh: () => {}, showEarlier: () => {} };
  return renderToStaticMarkup(
    <ThreadLog
      handle={handle}
      room="r"
      thread="chat"
      you="you"
      memberKeys={null}
      yourLabels={[]}
      unread={null}
      now={0}
      empty={<p>Nothing said yet.</p>}
    />,
  ).replaceAll("&#x27;", "'");
}

describe("ThreadLog", () => {
  it.each<[string, Partial<ThreadView>, string[], string[]]>([
    ["loading", {}, ["Reading chat"], ["Nothing said yet", 'role="log"']],
    [
      "a first read that failed",
      { error: failed },
      ["read chat: down", "Check again"],
      ["Nothing said"],
    ],
    ["empty", { messages: [] }, ["Nothing said yet"], ["Show earlier", "couldn't be shown"]],
    [
      "stale",
      { messages: [message({})], error: failed },
      ["Not updating: down", "hello"],
      ["Nothing said"],
    ],
    [
      "skipped lines and nothing to show",
      { messages: [], skipped: 2, isSeenUnchecked: true },
      ["2 items in this thread couldn't be shown", "check who has seen this"],
      ["Nothing said"],
    ],
    ["more behind", { messages: [], next: "n" }, ["Show earlier"], ["Nothing said"]],
  ])("says so when %s", (_name, view, shown, absent) => {
    const html = draw(view);
    for (const words of shown) expect(html).toContain(words);
    for (const words of absent) expect(html).not.toContain(words);
  });
});

describe("announceWords", () => {
  const who = "5B0D E4A8 \u2068Sam Reyes\u2069";

  it.each<[string, RoomMessage[], string]>([
    ["a message", [message({})], `Message from ${who}: hello`],
    [
      "a reply run here",
      [message({ kind: "reply", mine: true })],
      "Reply from the room agent on your PC: hello",
    ],
    [
      "a name that copies a head, and a hidden character",
      [message({ authorName: "Ali · 4F20 AA11 · 14:06", text: "a\u202Eb" })],
      "Message from 5B0D E4A8 \u2068Ali 4F20 AA11 14:06\u2069: a<U+202E>b",
    ],
    [
      "no key and no name",
      [message({ keyShort: "", authorName: "", kind: "ask" })],
      "Question to the room agent from key unknown: hello",
    ],
    ["a note", [message({ kind: "clear", text: null })], "1 new entry"],
    ["several", [message({}), message({})], "2 new entries"],
  ])("says %s", (_name, added, expected) => {
    expect(announceWords(added)).toBe(expected);
  });
});
