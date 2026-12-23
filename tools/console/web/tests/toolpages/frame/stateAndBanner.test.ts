// The state line and the banner come from the shell's D5 state until a status
// read lands, then from the check row the same way Settings > Tools words it.
import { describe, expect, it } from "vitest";
import type { ToolHealth } from "../../../src/api";
import { bannerFor } from "../../../src/toolpages/frame/head/bannerFor";
import { stampWords } from "../../../src/toolpages/frame/head/stampWords";
import { stateLineOf } from "../../../src/toolpages/frame/head/stateLine";
import { formatDayClock } from "../../../src/time";

const ON = { setUp: true, active: true, showTab: true };

function health(partial: Partial<ToolHealth> = {}): ToolHealth {
  return {
    id: "usage",
    name: "Usage tracker",
    group: "Extras",
    platform: "any",
    supportedHere: true,
    setupStatus: "done",
    state: "active",
    words: "state file updated 2m ago",
    fix: "",
    command: "",
    wired: true,
    active: true,
    ...partial,
  };
}

describe("stateLineOf", () => {
  it.each([
    ["not set up, before any read", { ...ON, setUp: false }, null, "ring", "Not set up"],
    ["Off, before any read", { ...ON, active: false }, null, "square", "Off"],
    ["no read yet", ON, null, null, ""],
    ["a down row", ON, health({ state: "down", words: "daemon not running" }), "cross", "Down"],
    ["an active row", ON, health(), "disc", "Active"],
  ] as const)("%s", (_, state, row, mark, word) => {
    const line = stateLineOf(state, row);
    expect([line.mark, line.word]).toEqual([mark, word]);
  });

  it("says checking… with no read and the stopped words when Off", () => {
    expect(stateLineOf(ON, null).words).toBe("checking…");
    expect(stateLineOf({ ...ON, active: false }, null).words).toBe("stopped; settings kept");
  });
});

describe("bannerFor", () => {
  it.each([
    ["Down first, even when not added", ON, health({ state: "down", wired: false }), "down"],
    ["set up but not added", ON, health({ wired: false }), "notWired"],
    ["Off from the shell, before any read", { ...ON, active: false }, null, "off"],
    ["Not set up from the shell, before any read", { ...ON, setUp: false }, null, "notSetUp"],
    ["an active row", ON, health(), null],
    ["no read yet", ON, null, null],
  ] as const)("%s", (_, state, row, kind) => {
    expect(bannerFor(state, row)).toBe(kind);
  });
});

describe("stampWords", () => {
  const now = new Date(2026, 11, 16, 15, 0).getTime();
  it.each([
    ["the same day", "last run finished (2026-12-16 14:00)", "last run finished (14:00)"],
    [
      "an earlier day",
      "last run finished (2026-12-10 14:00)",
      `last run finished (${formatDayClock("2026-12-10T14:00", now)})`,
    ],
    ["no stamp", "daemon not running", "daemon not running"],
  ])("%s", (_name, words, expected) => {
    expect(stampWords(words, now)).toBe(expected);
  });
});
