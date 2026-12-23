// A wait line under an agent in Home's tree: a polled wait says when it checks next, an event
// wait says since when; a time on another day carries its weekday.
import { expect, it } from "vitest";
import type { Wait } from "../../../../src/api/scheduler";
import { waitLine } from "../../../../src/shell/home/tree/waits/waitWords";

const NOW = new Date(2026, 11, 15, 14, 5);
const local = (day: number, hour: number, minute: number) =>
  new Date(2026, 11, day, hour, minute).toISOString();
const wait = (extra: Partial<Wait>): Wait => ({
  id: "w-0a1b2c3d",
  agent: "mgr-jobs",
  what: "PR #42 merges",
  since: local(15, 13, 40),
  nextCheck: null,
  itemId: "s-ae1b0001",
  ...extra,
});

it.each([
  ["next check today", { nextCheck: local(15, 14, 5) }, "next check 14:05"],
  ["next check another day", { nextCheck: local(16, 14, 5) }, "next check Wed 14:05"],
  ["since", {}, "since 13:40"],
])("wait line: %s", (_name, extra, tail) => {
  expect(waitLine(wait(extra), NOW)).toEqual({ what: "PR #42 merges", tail });
});
