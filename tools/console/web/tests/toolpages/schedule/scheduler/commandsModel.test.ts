// The Advanced block's pure words and list edits (ds7 6): the three state lines and the read
// failure, `used by`, the Arguments split, add, rename and remove, and list equality.
import { describe, expect, it } from "vitest";
import {
  argvOf,
  isSameList,
  parseAdvanced,
  rowsOf,
  stateLine,
  usedByWords,
  withEntry,
  withoutEntry,
} from "../../../../src/toolpages/schedule/scheduler/advanced/commandsModel";
import type { AdvancedView } from "../../../../src/toolpages/schedule/scheduler/advanced/commandsModel";

const RAW = {
  commands: {
    "todo-sync": ["whiteboard", "todo", "sync"],
    "digest-run": ["mail-digest", "run"],
    bad: "not a list",
  },
  state: "not_approved",
  approved_at: null,
  error: null,
  tool_clis: ["mail-digest", "whiteboard"],
  used_by: { "todo-sync": 1 },
  caps: { global_runs_per_hour: 40 },
  config_path: "tools/scheduler/config.toml",
};

function view(patch: Partial<AdvancedView> = {}): AdvancedView {
  return { ...parseAdvanced(RAW)!, ...patch };
}

describe("the Advanced block's words and list edits", () => {
  it("reads the provider's JSON defensively", () => {
    const parsed = parseAdvanced(RAW)!;
    expect(Object.keys(parsed.commands).sort()).toEqual(["digest-run", "todo-sync"]);
    expect([parsed.state, parsed.toolClis, parsed.caps.globalRunsPerHour]).toEqual([
      "notApproved",
      ["mail-digest", "whiteboard"],
      40,
    ]);
    expect(parseAdvanced(null)).toBeNull();
    expect(parseAdvanced({ state: "weird" })!.state).toBe("unknown");
  });

  it.each([
    [
      { state: "approved", approvedAt: "2026-12-10T14:02:00" },
      "Approved · 2 commands · approved 10 Dec 14:02",
    ],
    [{ state: "notApproved" }, "Not yet approved · 2 commands"],
    [{ state: "changed" }, "Changed outside the dialog · 2 commands"],
    [
      { state: "unknown", error: "scheduler exited 1" },
      "Couldn't read the allowed commands: scheduler exited 1",
    ],
  ] as const)("words the state line %#", (patch, words) => {
    expect(stateLine(view(patch)).words).toBe(words);
  });

  it("words usage, splits arguments, and edits the list", () => {
    expect([0, 1, 3].map(usedByWords)).toEqual([
      "not used yet",
      "used by 1 schedule",
      "used by 3 schedules",
    ]);
    expect(argvOf("whiteboard", "  todo   sync ")).toEqual(["whiteboard", "todo", "sync"]);
    const list = view().commands;
    expect(rowsOf(list).map((row) => row.name)).toEqual(["digest-run", "todo-sync"]);
    const added = withEntry(list, "wake", ["sleepmode", "wake"]);
    expect(Object.keys(added)).toHaveLength(3);
    const renamed = withEntry(list, "todo", ["whiteboard", "todo"], "todo-sync");
    expect(Object.keys(renamed).sort()).toEqual(["digest-run", "todo"]);
    expect(Object.keys(withoutEntry(list, "digest-run"))).toEqual(["todo-sync"]);
    expect(isSameList(list, { ...list })).toBe(true);
    expect(isSameList(list, withEntry(list, "todo-sync", ["whiteboard"]))).toBe(false);
    expect(isSameList(list, withoutEntry(list, "digest-run"))).toBe(false);
  });
});
