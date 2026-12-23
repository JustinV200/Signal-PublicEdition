// The typing line's words and watching: the count can't be forged by a name, you are left out,
// each person is said once per 10 s, and nobody stays typing after what was missed.
import { afterEach, describe, expect, it, vi } from "vitest";
import { publishRoomEvent, publishRoomResync } from "../../../src/api/rooms/bus";
import type { NamedKey } from "../../../src/api/rooms";
import { typingToSay } from "../../../src/rooms/chat/typingWords";
import { watchTyping } from "../../../src/rooms/chat/watchTyping";
import type { Typing } from "../../../src/rooms/chat/watchTyping";

const person = (keyShort: string, name: string): NamedKey => ({
  key: keyShort,
  name,
  keyShort,
  keyFull: keyShort,
});

const sam = person("5B0D E4A8", "Sam Reyes");
const ali = person("4F20 AA11", "Ali Khan");
const jo = person("1111 2222", "Jo");
const dana = person("3333 4444", "Dana");

const typing = (room: string, people: NamedKey[]) =>
  publishRoomEvent({ type: "room.typing", data: { id: "e", room, people } });

afterEach(() => vi.restoreAllMocks());

describe("typingToSay", () => {
  const sami = "5B0D E4A8 \u2068Sam Reyes\u2069";

  it.each<[string, NamedKey[], string]>([
    ["nobody", [], ""],
    ["one", [sam], `1 typing: ${sami}`],
    ["two", [sam, ali], `2 typing: ${sami}, 4F20 AA11 \u2068Ali Khan\u2069`],
    ["three", [sam, ali, jo], "3 typing"],
    ["four", [sam, ali, jo, dana], "4 typing"],
    [
      "a name that looks like a second person",
      [person("5B0D E4A8", "Sam, 4F20 AA11 Ali Khan")],
      "1 typing: 5B0D E4A8 \u2068Sam, 4F20 AA11 Ali Khan\u2069",
    ],
  ])("says %s", (_name, people, words) => {
    expect(typingToSay(people, new Map(), 0)).toBe(words);
  });

  it("says a person again only after 10 s", () => {
    const saidAt = new Map([[sam.key, 1000]]);
    expect(typingToSay([sam], saidAt, 10_999)).toBe("");
    expect(typingToSay([sam], saidAt, 11_000)).toContain("1 typing:");
    expect(typingToSay([sam, ali], saidAt, 2000)).toContain("2 typing:");
  });
});

describe("watchTyping", () => {
  it("hears this room without you, forgets on a resync, and stops", () => {
    const heard: Typing[] = [];
    const stop = watchTyping({ room: "r", you: ali.key }, new Map(), (now) => heard.push(now));
    typing("other", [sam]);
    typing("r", [sam, ali]);
    typing("r", [sam]);
    publishRoomResync();
    stop();
    typing("r", [jo]);

    expect(heard.map(({ people }) => people)).toEqual([[sam], [sam], []]);
    // Said the first time, not again straight after.
    expect(heard.map(({ said }) => said !== "")).toEqual([true, false, false]);
  });
});
