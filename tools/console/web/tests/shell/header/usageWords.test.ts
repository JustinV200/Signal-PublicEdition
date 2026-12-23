// The header's usage readout (ds1 3.2, plan D4): `Usage off` in words while
// the usage tool is off, only the ticked windows, `--` for a window that is
// unknown or past its reset, and the reset time on the 5-hour window only.
import { describe, expect, it } from "vitest";
import type { ToolSwitchRow, UsageInfo } from "../../../src/api";
import { usageView } from "../../../src/shell/header/usageWords";

const NOW = Date.parse("2026-12-15T12:00:00Z");
const LATER = "2026-12-15T14:10:00Z";
const EARLIER = "2026-12-15T11:00:00Z";

const usage: UsageInfo = {
  fiveHour: { usedPct: 41.6, resetsAt: LATER },
  sevenDay: { usedPct: 18, resetsAt: EARLIER },
  agents: 2,
  updatedAt: null,
  lastReading: null,
};

function usageRow(partial: Partial<ToolSwitchRow>): ToolSwitchRow[] {
  const base = { name: "Usage", needs: [], dependents: [], switches: ["active" as const] };
  return [{ id: "usage", setUp: true, active: true, showTab: false, ...base, ...partial }];
}

describe("usageView", () => {
  it.each([
    ["the tool off", usageRow({ active: false }), ["fiveHour"], usage, "Usage off"],
    ["not set up", usageRow({ setUp: false }), ["fiveHour"], usage, "Usage not set up"],
    ["no read yet", null, ["fiveHour"], null, "Usage not read yet"],
  ] as const)("%s reads in words", (_, rows, shown, info, text) => {
    expect(usageView({ usage: info, rows, shown, now: NOW })).toMatchObject({
      kind: "words",
      text,
    });
  });

  it("shows nothing with no window ticked (the tool on)", () => {
    expect(usageView({ usage, rows: usageRow({}), shown: [], now: NOW }).kind).toBe("hidden");
  });

  it("shows the ticked windows, a reset one as --, the reset time on the 5-hour only", () => {
    const view = usageView({ usage, rows: null, shown: ["fiveHour", "sevenDay"], now: NOW });
    expect(view.kind === "windows" && view.windows).toEqual([
      { name: "fiveHour", label: "5-hour", pct: 42, resets: expect.stringMatching(/^\d\d:\d\d$/) },
      { name: "sevenDay", label: "week", pct: null, resets: null },
    ]);
    expect(view.kind === "windows" && view.title).toMatch(
      /^Claude usage: 5-hour 42% \(resets .*\) · week --$/,
    );
  });

  // Today's file: no 5-hour window, the weekly one 53% and past its reset (read 10 Dec).
  const staleWeek: UsageInfo = {
    fiveHour: null,
    sevenDay: { usedPct: 53, resetsAt: "2026-12-13T07:00:00Z" },
    agents: 0,
    updatedAt: null,
    lastReading: {
      window: "sevenDay",
      usedPct: 53,
      at: "2026-12-10T14:02:00Z",
      source: "status_line",
    },
  };

  it("says why there is no reading when every window is unknown", () => {
    const view = usageView({
      usage: staleWeek,
      rows: null,
      shown: ["fiveHour", "sevenDay"],
      now: NOW,
    });
    expect(view).toMatchObject({ kind: "words" });
    const { text, title } = view as { text: string; title: string };
    expect(text).toMatch(/^No usage reading since .*10.* · source: status line only$/);
    expect(title).toMatch(
      /^The newest usage reading is from .*\((4d ago)\), from Claude Code's status line/,
    );
    expect(title).toContain("Headless and VS Code sessions don't report usage yet.");
  });

  it("says no session has reported when there is no last reading", () => {
    const view = usageView({
      usage: { ...staleWeek, lastReading: null },
      rows: null,
      shown: ["fiveHour"],
      now: NOW,
    });
    expect(view).toMatchObject({ text: "No usage reading yet · no session has reported one" });
  });
});
