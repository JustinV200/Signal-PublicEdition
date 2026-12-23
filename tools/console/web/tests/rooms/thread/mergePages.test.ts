// Joining pages goes by hash and place: a late message, a withdrawn one, a moved one, a gap.
import { describe, expect, it } from "vitest";
import type { RoomMessage, ThreadPage } from "../../../src/api/rooms";
import { mergeNewest, prependPage } from "../../../src/rooms/thread/data/mergePages";

/** Only the hash matters to a join. */
const messages = (hashes: string) =>
  hashes.split("").map((hash) => ({ hash }) as unknown as RoomMessage);
const page = (hashes: string, next: string | null = "older"): ThreadPage => ({
  messages: messages(hashes),
  next,
  skipped: 0,
  seen: [],
  unchecked: [],
});
const held = (hashes: string) => ({ messages: messages(hashes), next: "held" });
const read = (result: { messages: readonly RoomMessage[]; next: string | null } | null) =>
  result && [result.messages.map((one) => one.hash).join(""), result.next];

describe("mergeNewest", () => {
  it.each<[string, string, ThreadPage, [string, string | null] | null]>([
    ["new messages after what is held", "abcd", page("cde"), ["abcde", "held"]],
    ["a late message in the middle", "abcd", page("bxcd"), ["abxcd", "held"]],
    ["a removed line inside the page", "abcd", page("bd"), null],
    ["a message that moved out of the page", "abcd", page("bde"), null],
    ["a message that moved into it, once", "abcd", page("cad"), ["bcad", "held"]],
    ["a gap", "abc", page("xyz"), null],
    ["the whole thread", "abc", page("xy", null), ["xy", null]],
    [
      "a withdrawn first line, the page being the whole thread",
      "abc",
      page("bc", null),
      ["bc", null],
    ],
    ["earlier pages, kept while there is more behind", "abcd", page("cd"), ["abcd", "held"]],
    ["an emptied thread", "abc", page("", null), ["", null]],
    ["an empty page with more behind it", "abc", page(""), null],
  ])("joins %s", (_name, before, newest, expected) => {
    expect(read(mergeNewest(held(before), newest))).toEqual(expected);
  });
});

describe("prependPage", () => {
  it("puts an older page first, drops what is already held and takes its cursor", () => {
    expect(read(prependPage(held("cd"), page("abc", null)))).toEqual(["abcd", null]);
  });
});
