// The question events through the parser, and the answer route's request and
// reply: bad events are refused or read safely, Skip sends `skipped`, and a
// 400's words reach the caller.
import { afterEach, describe, expect, it, vi } from "vitest";
import { answerQuestion } from "../../../src/api";
import { parseServerEvent } from "../../../src/api/parse";

const QUESTION = "Which résumé should go with the Northwind application?";
const AT = "2026-12-15T14:05:00.123+00:00";

function parse(name: string, data: unknown) {
  return parseServerEvent(name, JSON.stringify(data));
}

afterEach(() => vi.unstubAllGlobals());

describe("question events", () => {
  it("parses a question event into the page's shape", () => {
    const event = parse("question", {
      id: "q-0123abcd",
      agent: "mgr-jobs",
      at: AT,
      route: "console",
      asker: "Job applications",
      repo: "Signal",
      questions: [
        "not a dict",
        {
          question: QUESTION,
          header: "Résumé",
          options: [{ label: "Base résumé" }, { description: "no label" }],
          recommended: "Base résumé",
        },
      ],
    });
    expect(event).toEqual({
      type: "question",
      data: {
        id: "q-0123abcd",
        agent: "mgr-jobs",
        asker: "Job applications",
        route: "console",
        repo: "Signal",
        room: null,
        at: AT,
        questions: [
          {
            question: QUESTION,
            header: "Résumé",
            options: [{ label: "Base résumé", description: "" }],
            multiSelect: false,
            recommended: "Base résumé",
          },
        ],
      },
    });
  });

  const NO_ROOM = { id: "", name: "", ask: "", note: "", askerId: "", askerKey: "" };

  it.each([
    ["no room fields", {}, null],
    ["empty and odd ones", { room: "", roomName: 3, ask: null }, null],
    [
      "the first four",
      { room: "c0de", roomName: "Website project", ask: "a1", note: "Answer only." },
      { ...NO_ROOM, id: "c0de", name: "Website project", ask: "a1", note: "Answer only." },
    ],
    ["only the room", { room: "c0de" }, { ...NO_ROOM, id: "c0de" }],
    ["only the name", { roomName: "Website project" }, { ...NO_ROOM, name: "Website project" }],
    ["only the ask", { ask: "a1" }, { ...NO_ROOM, ask: "a1" }],
    ["only the note", { note: "Answer only." }, { ...NO_ROOM, note: "Answer only." }],
    ["only the asker's id", { askerId: "K7Q4-MZ2A" }, { ...NO_ROOM, askerId: "K7Q4-MZ2A" }],
    ["only the asker's key", { askerKey: "ab" }, { ...NO_ROOM, askerKey: "ab" }],
    ["only the bridge's mark", { fromRoom: true }, NO_ROOM],
  ])("reads the room from %s", (_why, fields, room) => {
    const event = parse("question", { id: "q-1", questions: [{ question: "Q?" }], ...fields });
    expect(event).toMatchObject({ data: { room } });
  });

  it.each([
    ["no id", "question", { questions: [{ question: "Q?" }] }],
    ["no usable question", "question", { id: "q-1", questions: [{ header: "H" }] }],
    ["no questionId", "question_resolved", { outcome: "answered" }],
  ])("refuses an event with %s", (_why, name, data) => {
    expect(() => parse(name, data)).toThrow();
  });

  it("reads an unknown outcome as cancelled", () => {
    expect(parse("question_resolved", { questionId: "q-1", outcome: "weird" })).toEqual({
      type: "question_resolved",
      data: { questionId: "q-1", agent: "", outcome: "cancelled" },
    });
  });
});

describe("answerQuestion", () => {
  /** A fetch that replies once; returns the body the page sent. */
  function reply(status: number, body: unknown) {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }));
    vi.stubGlobal("fetch", fetchMock);
    return () => JSON.parse(fetchMock.mock.calls[0][1].body as string);
  }

  it.each([
    [
      { [QUESTION]: "Base résumé" },
      { answered: true },
      { id: "q-1", answers: { [QUESTION]: "Base résumé" } },
      true,
    ],
    [null, { answered: false }, { id: "q-1", skipped: true }, false],
  ])("posts answers or a skip and reads answered", async (answers, replied, sent, taken) => {
    const body = reply(200, replied);
    expect(await answerQuestion("q-1", answers)).toBe(taken);
    expect(body()).toEqual(sent);
  });

  it("rejects with the server's words on a 400", async () => {
    reply(400, { error: "nope" });
    await expect(answerQuestion("q-1", { [QUESTION]: "x" })).rejects.toThrow("nope");
  });
});
