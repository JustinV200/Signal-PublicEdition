// The room message event's fields: a saved room or sender stays chosen whatever can be read, a
// name can't pass for the page's own words, who and what is offered, the note under the Action
// select, and a failed read in words.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { RequestError } from "../../../../../src/api/client";
import type { Member, RoomRow } from "../../../../../src/api/rooms";
import type { EventOptions } from "../../../../../src/toolpages/schedule/scheduler/form/events";
import { RoomFields } from "../../../../../src/toolpages/schedule/scheduler/form/events/rooms/RoomFields";
import { roomActionHint } from "../../../../../src/toolpages/schedule/scheduler/form/events/rooms/roomActionHint";
import {
  namedLabel,
  roomHint,
  roomOptions,
  senderHint,
  senderOptions,
} from "../../../../../src/toolpages/schedule/scheduler/form/events/rooms/roomChoices";
import {
  failureWords,
  useRoomReads,
} from "../../../../../src/toolpages/schedule/scheduler/form/events/rooms/useRoomReads";
import type { ReadOf } from "../../../../../src/toolpages/schedule/scheduler/form/events/rooms/useRoomReads";
import { newDraft } from "../../../../../src/toolpages/schedule/scheduler/form/model/draft";
import type { FormDraft } from "../../../../../src/toolpages/schedule/scheduler/form/model/draft";

const ROOM = "7f3a".repeat(16);
const SAM = "5b0d".repeat(16);
const ME = "aa01".repeat(16);

const room = (id: string, state = "normal", name = "Website project") =>
  ({ id, name, standing: { state } }) as RoomRow;
const member = (key: string, you = false, name = "Sam Reyes") =>
  ({ key, keyShort: key.slice(0, 4), name, you, label: null, labelText: "" }) as Member;
const ready = <T,>(data: T): ReadOf<T> => ({ status: "ready", data });
const READING = { status: "reading" } as const;
const FAILED = { status: "failed", words: "no daemon", retry: () => {} } as const;

const fields = (draft: Partial<FormDraft>, rooms: EventOptions["rooms"]) =>
  renderToStaticMarkup(
    <RoomFields
      draft={{ ...newDraft(), triggerMode: "event", eventKind: "room_message", ...draft }}
      set={() => {}}
      errors={{}}
      options={{ rooms, tools: [] } as unknown as EventOptions}
    />,
  );

/** The saved value is offered once, under `words`, and is the one selected. */
function expectKept(
  options: { value: string; label: string }[],
  saved: string,
  words: string,
  markup: string,
) {
  const found = options.filter(({ value }) => value === saved);
  expect(found).toHaveLength(1);
  expect(found[0].label).toContain(words);
  expect(markup).toContain(`<option value="${saved}" selected="">`);
}

describe("a saved room or sender stays the chosen value", () => {
  it.each<[string, ReadOf<RoomRow[]>, string]>([
    ["reading", READING, "(reading its name…)"],
    ["failed", FAILED, "(couldn't check its name)"],
    ["not in the list", ready([room("0".repeat(64))]), "(unknown: not on this PC)"],
    ["left", ready([room(ROOM, "left")]), '"\u2068Website project\u2069"'],
  ])("room: %s", (_name, rooms, words) => {
    const markup = fields({ room: ROOM }, { rooms, members: { status: "idle" } });
    expectKept(roomOptions(rooms, ROOM), ROOM, words, markup);
    expect(markup).toContain('<option value="">any room (not direct messages)</option>');
  });

  it.each<[string, string, ReadOf<Member[]>, string, string]>([
    ["no room", "", { status: "idle" }, SAM, "(name not shown: no room picked)"],
    ["reading", ROOM, READING, SAM, "(reading the name…)"],
    ["failed", ROOM, FAILED, SAM, "(couldn't check the name)"],
    ["not in the room", ROOM, ready([member(ME, true)]), SAM, "(unknown: not in this room)"],
    ["you", ROOM, ready([member(ME, true)]), ME, "(you: your own messages never start it)"],
  ])("sender: %s", (_name, roomId, members, saved, words) => {
    const rooms = ready([room(ROOM)]);
    const markup = fields({ room: roomId, sender: saved }, { rooms, members });
    expectKept(senderOptions(members, roomId, saved), saved, words, markup);
  });
});

it.each([
  'x" (unknown: not on this PC)',
  "x\u201d (you)",
  "x'' (you)",
  "Sam\u1425 (you)",
  "x \uFF08you\uFF09",
  "x \uFE59you\uFE5A",
  "x \u207Dyou\u207E",
  "x \u208Dyou\u208E",
  "\u202Eabc",
  "a\nb",
  "n".repeat(200),
])("a name can't pass for our words: %j", (name) => {
  expect(namedLabel("7f3a7f3a", name)).toMatch(
    /^7f3a7f3a "\u2068[^"\u201c\u201d()\uFF08\uFF09\uFE59\uFE5A\u207D\u207E\u208D\u208E\u2068\u2069\n]*\u2069"$/,
  );
});

it.each(["()", "   "])("a name with nothing left says so inside its quotes: %j", (name) => {
  expect(namedLabel("7f3a7f3a", name)).toBe('7f3a7f3a "\u2068(no name)\u2069"');
});

it("you and rooms you're out of aren't offered, and people alike differ by key", () => {
  const rooms = ["normal", "left", "removed", "ended"].map((state, index) =>
    room(String(index).repeat(64), state),
  );
  expect(roomOptions(ready(rooms), "").map(({ value }) => value)).toEqual(["0".repeat(64)]);
  const members = [member(ME, true), member(SAM), member("77ee".repeat(16))];
  expect(senderOptions(ready(members), ROOM, "").map(({ label }) => label)).toEqual([
    '5b0d "\u2068Sam Reyes\u2069"',
    '77ee "\u2068Sam Reyes\u2069"',
  ]);
});

it.each<[string, string, string]>([
  ["none saved", "", "messages in every room you're in, not direct messages"],
  ["one picked", ROOM, "Only messages in this room."],
])("the Room line, %s", (_name, saved, words) => {
  expect(roomHint(ready([room(ROOM)]), saved, true)).toEqual({ words, isWarning: false });
});

it.each<[string, string, string, string]>([
  ["no room, anyone", "", "", "Anyone. To pick one person, pick a room first."],
  ["no room, one saved", "", SAM, "Only this member, in any room (not direct messages)."],
  ["a room, anyone", ROOM, "", "anyone: every member but you"],
  ["a room, one picked", ROOM, SAM, "The preview and the run history call them 5b0d5b0d."],
])("the Sender line, %s", (_name, roomId, saved, words) => {
  const members: ReadOf<Member[]> = roomId ? ready([member(SAM)]) : { status: "idle" };
  expect(senderHint(members, roomId, saved)).toEqual({ words, isWarning: false });
});

it("says the members are still being read while the room list is", () => {
  function Probe() {
    const { members } = useRoomReads(true, ROOM);
    return <>{senderHint(members, ROOM, SAM).words}</>;
  }
  expect(renderToStaticMarkup(<Probe />)).toBe("Reading the members\u2026");
});

it.each<[string, EventOptions["rooms"], number]>([
  ["rooms", { rooms: FAILED, members: { status: "idle" } }, 1],
  ["members", { rooms: ready([room(ROOM)]), members: FAILED }, 1],
  ["neither", { rooms: ready([room(ROOM)]), members: ready([]) }, 0],
])("offers Check again for a failed read: %s", (_name, rooms, buttons) => {
  expect(fields({ room: ROOM }, rooms).split(">Check again<")).toHaveLength(buttons + 1);
});

describe("the note under Action", () => {
  it.each<[FormDraft["actionKind"], boolean, string | null]>([
    ["prompt_main", false, "warning"],
    ["start_manager", false, "warning"],
    ["run_skill", false, "warning"],
    ["tool_command", false, "plain"],
    ["notify", false, null],
    ["notify", true, "warning"],
  ])("%s, handed to Main %s: %s, and none for a mail event", (actionKind, handToMain, look) => {
    const draft: FormDraft = { ...newDraft(), triggerMode: "event", actionKind, handToMain };
    const hint = roomActionHint({ ...draft, eventKind: "room_message" });
    const markup = renderToStaticMarkup(<>{hint}</>);
    expect(markup.includes("Someone else")).toBe(look !== null);
    expect(markup.includes("! Someone")).toBe(look === "warning");
    expect(roomActionHint({ ...draft, eventKind: "mail" })).toBeUndefined();
  });
});

it.each<[string, Error, string]>([
  ["no route", new RequestError("/api/rooms: HTTP 404", null), "this console can't list rooms yet"],
  [
    "daemon down",
    new RequestError("The rooms daemon isn't running.", {
      code: "daemon_down",
      fix: "Start it from setup.",
    }),
    "The rooms daemon isn't running. Start it from setup",
  ],
])("a failed read in words: %s", (_name, error, words) => {
  expect(failureWords(error)).toBe(words);
  const hint = roomHint({ status: "failed", words, retry: () => {} }, "", false);
  expect(hint.words).toBe(
    "Rooms isn't set up on this PC. Only any room (not direct messages) can be picked.",
  );
});
