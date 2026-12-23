// The Status panel's rows in words: the Switches row follows the tool's own
// switches, a tool with nothing to add says so, and Needed by comes from the
// other tools' rows.
import { describe, expect, it } from "vitest";
import { parseHealth } from "../../../src/api";
import type { AutostartFacts, StatusData, ToolSwitchRow } from "../../../src/api";
import { statusRows } from "../../../src/toolpages/frame/side/statusRows";

const ON = { setUp: true, active: true, showTab: false };
const switchRow = (id: string, partial: Partial<ToolSwitchRow> = {}): ToolSwitchRow => ({
  id,
  name: id,
  setUp: true,
  active: true,
  showTab: false,
  needs: [],
  dependents: [],
  switches: ["active", "showTab"],
  ...partial,
});
const STATUS: StatusData = {
  row: null,
  checkedAt: "2026-12-15T14:00:00Z",
  mcp: [],
  hooks: [],
  autostart: null,
  autostartError: null,
  stateFolder: null,
  log: null,
};
const task = (partial: Partial<AutostartFacts>): AutostartFacts => ({
  name: "Signal rcs daemon",
  state: "on",
  running: true,
  nextRun: null,
  lastRun: null,
  lastResult: null,
  when: { kind: "logon", times: [], minutes: null },
  ...partial,
});
const wiredRow = parseHealth([{ id: "browser", state: "active", wired: true, active: true }])[0];
const TWO_SERVERS: StatusData = {
  ...STATUS,
  mcp: ["browser", "browser-docker"],
  row: wiredRow,
};

function words(input: Partial<Parameters<typeof statusRows>[0]>): Record<string, string> {
  const rows = statusRows({
    tool: "sessions",
    name: "Sessions",
    state: ON,
    switchRow: null,
    allRows: [],
    status: STATUS,
    ...input,
  });
  return Object.fromEntries(rows.map((row) => [row.name, row.words]));
}

describe("statusRows", () => {
  it.each([
    [
      "sessions has only Show tab",
      { switchRow: switchRow("sessions", { switches: ["showTab"] }) },
      "Switches",
      "Active always on: it runs main and the managers · Show tab Off",
    ],
    [
      "a tool with both switches",
      { switchRow: switchRow("sessions") },
      "Switches",
      "Active On · Show tab Off",
    ],
    [
      "a tool that isn't set up",
      { state: { ...ON, setUp: false } },
      "Switches",
      "only Set up: no switches until it's set up",
    ],
    ["no server and no hooks", {}, "Claude Code", "nothing to add (no server or hooks)"],
    [
      "mail-digest has its own words for nothing to add",
      { tool: "mail-digest" },
      "Claude Code",
      "nothing to add · it runs its own locked-down Claude",
    ],
    [
      "two servers",
      { status: TWO_SERVERS },
      "Claude Code",
      "added · browser and browser-docker servers",
    ],
    ["no scheduled task", {}, "Runs at logon", "no scheduled task"],
    [
      "a daily task",
      {
        status: {
          ...STATUS,
          autostart: task({
            name: "Signal mail digest",
            running: false,
            when: { kind: "daily", times: ["07:00"], minutes: null },
          }),
        },
      },
      "Runs at logon",
      "on · Signal mail digest · daily 07:00",
    ],
    [
      "an interval task",
      {
        status: {
          ...STATUS,
          autostart: task({
            name: "Signal calendar agenda cache",
            when: { kind: "interval", times: [], minutes: 10 },
          }),
        },
      },
      "Runs at logon",
      "on · Signal calendar agenda cache · every 10 min",
    ],
    [
      "a logon daemon running",
      { status: { ...STATUS, autostart: task({}) } },
      "Runs at logon",
      "on · Signal rcs daemon · running",
    ],
    [
      "a logon daemon stopped",
      { status: { ...STATUS, autostart: task({ running: false }) } },
      "Runs at logon",
      "on · Signal rcs daemon · not running",
    ],
    [
      "a missing task",
      {
        status: {
          ...STATUS,
          autostart: task({ name: "Signal job applications", state: "missing", when: null }),
        },
      },
      "Runs at logon",
      "missing · Signal job applications",
    ],
  ] as const)("%s", (_, input, name, expected) => {
    expect(words(input)[name]).toBe(expected);
  });

  it("works Needed by out from the other tools' rows and drops an empty Needs", () => {
    const rows = words({
      allRows: [
        switchRow("sessions"),
        switchRow("mail-digest", { name: "Mail digest", needs: ["sessions"] }),
      ],
    });
    expect(rows["Needed by"]).toBe("Mail digest");
    expect("Needs" in rows).toBe(false);
  });
});
