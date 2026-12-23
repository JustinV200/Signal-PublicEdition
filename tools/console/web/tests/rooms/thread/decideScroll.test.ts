// The four scroll rules and their branches, one row each.
import { describe, expect, it } from "vitest";
import { addedRows, decideScroll } from "../../../src/rooms/thread/scroll/decideScroll";
import type { ScrollDecision, ScrollInput } from "../../../src/rooms/thread/scroll/decideScroll";

const theirs = (hash: string, at: number) => ({ hash, at, mine: false });
const yours = (hash: string, at: number) => ({ hash, at, mine: true });
// A view of 420 over content that ended at 1000 before anything came.
const base: ScrollInput = {
  isFirstFill: false,
  startAt: null,
  isFollowing: false,
  hasEndMoved: false,
  end: 1000,
  added: [],
  anchor: { hash: "a", at: 300 },
  heldHashes: new Set(["a", "b", "n1", "n2"]),
};
const end: ScrollDecision = { move: { to: "end" }, newCount: "clear" };
const toRow = (hash: string, count: number): ScrollDecision => ({
  move: { to: "row", hash },
  newCount: { set: count },
});
const hold = { to: "hold" as const, hash: "a", at: 300 };
// 40 and 330 added with 60 under them: the end moves by 430, past where the first one starts.
const tooTall = { end: 1430, hasEndMoved: true };
const others = Array.from({ length: 29 }, (_, i) => theirs(`n${i}`, 1420 + i * 40));

describe("decideScroll", () => {
  it.each<[string, Partial<ScrollInput>, ScrollDecision]>([
    ["a first fill goes to the end", { isFirstFill: true }, end],
    [
      "a first fill goes to the first unread",
      { isFirstFill: true, startAt: "b" },
      { move: { to: "row", hash: "b" }, newCount: "keep" },
    ],
    ["a first fill without that row goes to the end", { isFirstFill: true, startAt: "x" }, end],
    [
      "following, rows that fit go to the end",
      { isFollowing: true, end: 1040, added: [theirs("n1", 1420)] },
      end,
    ],
    [
      "following, rows that don't fit start at the first",
      { isFollowing: true, ...tooTall, added: [theirs("n1", 1420), theirs("n2", 1460)] },
      toRow("n1", 1),
    ],
    [
      "one of yours among 29 of others' that don't fit",
      { end: 2700, added: [...others, yours("mine", 2600)] },
      toRow("n0", 29),
    ],
    ["yours alone and short goes to the end", { end: 1040, added: [yours("n1", 1420)] }, end],
    [
      "yours alone and taller than the view starts at its first line",
      { end: 1500, added: [yours("n1", 1420)] },
      toRow("n1", 0),
    ],
    [
      "a reader further up with a count gets it set, not added to",
      { ...tooTall, added: [theirs("n1", 1420), yours("n2", 1460)] },
      toRow("n1", 1),
    ],
    [
      "following, a moved end is gone to",
      { isFollowing: true, hasEndMoved: true },
      { move: { to: "end" }, newCount: "keep" },
    ],
    [
      "following, an unmoved end writes nothing",
      { isFollowing: true },
      { move: { to: "stay" }, newCount: "keep" },
    ],
    [
      "not following, the row holds and others are counted",
      { added: [theirs("n1", 1420), theirs("n2", 1460)] },
      { move: hold, newCount: { add: 2 } },
    ],
    ["an earlier page counts nothing", {}, { move: hold, newCount: "keep" }],
    [
      "with nothing to hold, it stays",
      { anchor: { hash: "gone", at: 3 } },
      { move: { to: "stay" }, newCount: "keep" },
    ],
  ])("%s", (_name, input, expected) => {
    expect(decideScroll({ ...base, ...input })).toEqual(expected);
  });

  it.each<[string, string, string]>([
    ["at the end", "abcd", "cd"],
    ["not a late one in the middle or an earlier page", "xaybz", "z"],
    ["after a withdrawn last one", "ac", "c"],
  ])("counts as added what is %s", (_name, now, added) => {
    const rows = now.split("").map((hash) => ({ hash }));
    expect(addedRows(new Set(["a", "b"]), rows).map((one) => one.hash)).toEqual(added.split(""));
  });
});
