// A row's lines and captions, and the action and made-by words, in the page's words.
import { describe, expect, it } from "vitest";
import {
  actionWords,
  madeByWords,
  nameOfTree,
} from "../../../../src/toolpages/schedule/scheduler/data/actionWords";
import {
  captionOf,
  lineThree,
  lineTwo,
} from "../../../../src/toolpages/schedule/scheduler/data/rowWords";
import type { AgentTree } from "../../../../src/api";
import { NOW, at, makeRow } from "./fixture";

const NAME_OF = (id: string) =>
  id === "mgr-jobs" ? "M2 wave 0" : id === "main-0001" ? "Main" : id;
const line2 = (extra: Parameters<typeof makeRow>[0]) => lineTwo(makeRow(extra), NOW).join(" · ");
const line3 = (extra: Parameters<typeof makeRow>[0]) => {
  const three = lineThree(makeRow(extra), NOW, NAME_OF);
  if (!three) return null;
  const result = three.result ? ` ${three.result.word}` : "";
  return [`${three.when}${result}`, three.reason, three.action, three.madeBy]
    .filter(Boolean)
    .join(" | ");
};

describe("row lines", () => {
  it.each([
    ["a named row", {}, "Weekdays at 8:00 AM · next tomorrow 08:00"],
    ["an unnamed row leaves the trigger to line 1", { name: "" }, "next tomorrow 08:00"],
    [
      "paused: no next run",
      { state: "paused", nextRun: null } as const,
      "Weekdays at 8:00 AM · no next run",
    ],
    [
      "a wait on an event",
      {
        source: "agent",
        state: "watching",
        nextRun: null,
        checkedWords: "Checked every 5 minutes",
        since: at(0, 13, 40),
      } as const,
      "Weekdays at 8:00 AM · Checked every 5 minutes · since 13:40",
    ],
    [
      "an ended wait whose schedule is gone",
      {
        source: "agent",
        state: "ended",
        itemId: null,
        nextRun: null,
        endedWords: "its schedule is gone",
      } as const,
      "Ended · its schedule is gone",
    ],
    [
      "a setup logon task",
      {
        source: "setup",
        isLogon: true,
        nextRun: null,
        state: "on",
        triggerWords: "At logon",
      } as const,
      "At logon",
    ],
  ])("line 2: %s", (_name, extra, expected) => {
    expect(line2(extra)).toBe(expected);
  });

  it.each([
    [
      "a result and its reason",
      {},
      "last 08:00 today ran | sent to Main | prompt to Main | made by Main",
    ],
    ["never run", { lastRun: null }, "never run yet | prompt to Main | made by Main"],
    [
      "a contract row with no result keeps its detail",
      {
        source: "tool",
        item: null,
        lastRun: { at: at(0, 7), result: null, reason: "woken by the keyboard", link: null },
      } as const,
      "last 07:00 today | woken by the keyboard",
    ],
    [
      "a failed setup task",
      {
        source: "setup",
        item: null,
        lastRun: { at: at(0, 6), result: "failed", reason: "", link: null },
      } as const,
      "last 06:00 today failed",
    ],
    [
      "a wait never fired",
      { source: "agent", lastRun: null } as const,
      "never fired | prompt to Main",
    ],
    ["a logon task has no line 3", { source: "setup", isLogon: true } as const, null],
  ])("line 3: %s", (_name, extra, expected) => {
    expect(line3(extra)).toBe(expected);
  });

  it("captions Blocked and Missing rows", () => {
    expect(captionOf(makeRow({ state: "blocked" }))).toMatch(/^Approve the allowed commands/);
    expect(captionOf(makeRow({ state: "missing", tool: "rcs" }))).toBe(
      "The task is gone: Set up again puts it back.",
    );
    expect(captionOf(makeRow())).toBeNull();
  });

  it("captions a row changed outside Signal, after Missing", () => {
    const words = "Task Scheduler runs it at 07:30; Signal's settings say 07:00";
    expect(captionOf(makeRow({ changedOutside: words }))).toBe(
      `Changed outside Signal: ${words}. Edit and Save sets one time everywhere.`,
    );
    expect(captionOf(makeRow({ state: "missing", changedOutside: words }))).toMatch(
      /^The task is gone/,
    );
  });
});

describe("action and made-by words", () => {
  it.each([
    [{ kind: "prompt_main" }, "prompt to Main"],
    [{ kind: "start_manager", model: "opus" }, "start a manager (opus)"],
    [{ kind: "run_skill", name: "review" }, "run the review skill"],
    [
      { kind: "tool_command", command: "whiteboard-todo-sync" },
      "run the allowed command whiteboard-todo-sync",
    ],
    [{ kind: "notify", channels: ["phone", "brief"] }, "notify by phone and brief"],
    [
      { kind: "notify", channels: ["phone"], hand_to_main: true },
      "notify by phone, and hand the event to Main",
    ],
    [{ kind: "message_agent", agent: "mgr-jobs" }, "message M2 wave 0"],
    [{ kind: "something_new" }, "something_new"],
  ])("action %j", (action, words) => {
    expect(actionWords(action, NAME_OF)).toBe(words);
  });

  it.each([
    ["page", "made by you"],
    ["main", "made by Main"],
    ["agent:mgr-jobs", "made by M2 wave 0"],
    ["agent:gone-1", "made by gone-1"],
    ["", null],
  ])("made by %j", (createdBy, words) => {
    expect(madeByWords(createdBy, NAME_OF)).toBe(words);
  });

  it("names agents from the tree, falling back to the id", () => {
    const node = (id: string, name: string) => ({ id, name }) as never;
    const tree = {
      main: node("main-0001", "Main"),
      managers: [node("mgr-jobs", "Jobs")],
    } as AgentTree;
    const nameOf = nameOfTree(tree);
    expect([nameOf("main"), nameOf("main-0001"), nameOf("mgr-jobs"), nameOf("zzz")]).toEqual([
      "Main",
      "Main",
      "Jobs",
      "zzz",
    ]);
  });
});
