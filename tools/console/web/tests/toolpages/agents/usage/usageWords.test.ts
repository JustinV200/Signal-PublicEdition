// The usage page's words: the tab's percent or `no reading`, a window's three lines
// (the weekly one with its weekday), and the agents line in singular and plural.
import { describe, expect, it } from "vitest";
import { parseUsageView } from "../../../../src/toolpages/agents/usage/parse";
import { guardWords } from "../../../../src/toolpages/agents/usage/guardWords";
import {
  agentsLine,
  noReadingLine,
  usageTabWords,
  windowWords,
} from "../../../../src/toolpages/agents/usage/usageWords";

const NOW = Date.parse("2026-12-15T12:00:00");
const view = (partial: Record<string, unknown> = {}) =>
  parseUsageView({
    has_file: true,
    five_hour: {
      used_pct: 41.6,
      resets_at: "2026-12-15T13:20:00",
      changed_at: "2026-12-15T11:51:00",
      seen_at: "2026-12-15T11:58:00",
      source: "claude /usage",
    },
    seven_day: { used_pct: 18, resets_at: "2026-12-18T07:00:00", changed_at: null },
    agents: 5,
    sessions: 2,
    ...partial,
  });

describe("usage words", () => {
  it.each([
    ["both windows", view(), "42%"],
    ["a missing 5-hour window", view({ five_hour: null }), "no reading"],
    ["no state file", view({ has_file: false }), "no reading"],
    ["unreadable data", null, ""],
  ])("tab words: %s", (_, data, words) => {
    expect(usageTabWords(data)).toBe(words);
  });

  it("words the windows, with the weekday on the weekly one", () => {
    const data = view();
    expect(windowWords(data!.fiveHour!, NOW, false)).toEqual({
      used: "42% used",
      resets: "resets 13:20 (in 1 h 20 m)",
      reading: "from claude /usage · 2m ago",
    });
    const weekly = windowWords(data!.sevenDay!, NOW, true);
    expect(weekly.resets).toMatch(/^resets \S+ 07:00 \(in 2 d 19 h\)$/);
    expect(weekly.reading).toBe("");
    const fable = view({
      fable_week: {
        used_pct: 8,
        resets_at: "2026-12-18T07:00:00",
        source: "stream",
        changed_at: "2026-12-15T11:00:00",
      },
    });
    expect(windowWords(fable!.fableWeek!, NOW, true).reading).toBe(
      "from the agent stream · 1h ago",
    );
  });

  it("words a missing window with the age of the last reading", () => {
    const last = view({
      last_reading: {
        window: "seven_day",
        used_pct: 53,
        at: "2026-12-10T14:02:00",
        source: "stream",
      },
    })!.lastReading;
    expect(noReadingLine(last, NOW)).toMatch(/^no reading since .*10.* 14:02 \(4d ago\)$/);
    expect(noReadingLine(null, NOW)).toBe("no reading yet");
  });

  it("uses singular forms for 1", () => {
    expect(agentsLine(view()!)).toBe("5 subagents running across 2 Claude sessions");
    expect(agentsLine(view({ agents: 1, sessions: 1 })!)).toBe(
      "1 subagent running across 1 Claude session",
    );
  });
});

const GUARD = {
  verdict: "pause",
  reason: "No fresh usage reading.",
  cost_today_usd: 12.34,
  guard: { pause_when_unknown: true, daily_cost_usd: 150 },
  cli_poll: {
    polled_at: "2026-12-15T11:55:00",
    note: "The last /usage poll failed at 11:55: boom.",
  },
};

describe("guard words", () => {
  it.each([
    [
      "paused with an unknown reading and a failed poll",
      GUARD,
      {
        status: "New agents: paused",
        reason: "No fresh usage reading.",
        cost: "Today's agent cost: $12.34 (budget $150 when usage is unknown)",
        unknown: "When usage is unknown: pause new agents. Change this in Settings.",
        poll: "The last /usage poll failed at 11:55: boom.",
      },
    ],
    [
      "going ahead, pacing by cost, no budget, no poll yet",
      {
        verdict: "go",
        cost_today_usd: 0,
        guard: { pause_when_unknown: false, daily_cost_usd: 0 },
        cli_poll: {},
      },
      {
        status: "New agents: going ahead",
        reason: "",
        cost: "Today's agent cost: $0.00 (no budget set)",
        unknown: "When usage is unknown: go by today's cost. Change this in Settings.",
        poll: "No /usage poll has run yet.",
      },
    ],
  ])("words %s", (_, raw, lines) => {
    const guard = view({ guard: raw })!.guard!;
    expect(guardWords(guard, NOW)).toEqual(lines);
  });

  it("reads no guard when the tool didn't answer or said something odd", () => {
    expect(view({ guard: null })!.guard).toBeNull();
    expect(view({ guard: { verdict: "maybe" } })!.guard).toBeNull();
  });
});
