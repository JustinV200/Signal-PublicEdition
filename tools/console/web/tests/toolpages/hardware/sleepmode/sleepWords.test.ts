// The Sleep mode page's words, one table per piece over ds6 spec 3's states. Times are local, so
// the fixtures build them with the local-time constructor.
import { describe, expect, it } from "vitest";
import { parseSleepView } from "../../../../src/toolpages/hardware/sleepmode/parse";
import {
  advancedWords,
  lightRows,
  screenRows,
  sleepTabWords,
  stateWords,
} from "../../../../src/toolpages/hardware/sleepmode/sleepWords";

const local = (day: number, hour: number, minute = 0) =>
  new Date(2026, 11, day, hour, minute).toISOString();
const NOW = new Date(2026, 11, 15, 22, 40).getTime();
const LIGHTS = { enabled: true, openrgb_path: "C:/Apps/OpenRGB/OpenRGB.exe", openrgb_found: true };
const RESTORE = "OpenRGB loaded the `day` profile";
const view = (extra: Record<string, unknown>) =>
  parseSleepView({ asleep: false, keeper_running: true, lights: LIGHTS, ...extra })!;

const ASLEEP = {
  asleep: true,
  since: local(15, 22, 40),
  wake_at: local(16, 7),
  lighting: ["OpenRGB turned off 3 of 4 devices"],
};
const WOKE = { woke_at: local(16, 7), woke_by: "schedule", since: local(15, 22, 40) };

describe("state, tab, screens and lights words", () => {
  it.each([
    [
      "asleep with a wake time",
      ASLEEP,
      "on until 07:00",
      "Sleep mode is on",
      "until 07:00 Wed 16 Dec (in 8 h 20 m) · since 22:40 Tue 15 Dec",
    ],
    [
      "asleep without one",
      { ...ASLEEP, wake_at: null },
      "on",
      "Sleep mode is on",
      "no wake time: say good morning, press Wake, or touch the mouse or keyboard · since 22:40 Tue 15 Dec",
    ],
    [
      "keeper down",
      { ...ASLEEP, keeper_running: false },
      "on until 07:00 · keeper down",
      "Sleep mode is on",
      undefined,
    ],
    [
      "woken by schedule",
      WOKE,
      "",
      "Sleep mode is off",
      "since 07:00 Wed 16 Dec, woken by schedule",
    ],
    ["never used", {}, "", "Sleep mode is off", "it hasn't been used yet"],
  ])("%s", (_name, raw, tab, title, line) => {
    const state = stateWords(view(raw), NOW);
    expect(sleepTabWords({ asleep: false, keeper_running: true, ...raw })).toBe(tab);
    expect(state.title).toBe(title);
    if (line) expect(state.line).toBe(line);
  });

  it("names a screen by friendly name or device name, in words", () => {
    const rows = screenRows(
      view({
        monitors: [
          {
            device_name: "\\\\.\\DISPLAY1",
            friendly_name: "",
            method: "ddc-off",
            detail: "read back: off",
          },
          {
            device_name: "\\\\.\\DISPLAY3",
            friendly_name: "PROJ-1",
            method: "night-sky",
            is_projector: true,
          },
          { device_name: "x", friendly_name: "Odd", method: "mystery" },
        ],
      }).screens,
    );
    expect(rows).toEqual([
      {
        key: "\\\\.\\DISPLAY1",
        isProjector: false,
        method: "powered off over DDC/CI",
        detail: "read back: off",
      },
      { key: "PROJ-1", isProjector: true, method: "night sky", detail: "" },
      { key: "Odd", isProjector: false, method: "mystery", detail: "" },
    ]);
  });

  it.each([
    [
      "asleep",
      ASLEEP,
      ["In sleep mode", "OpenRGB", "Now", "Last sleep"],
      "off since 22:40 (sleep mode)",
    ],
    [
      "awake with the restore line",
      { ...WOKE, lighting: [...ASLEEP.lighting, RESTORE] },
      ["In sleep mode", "OpenRGB", "Now", "Last sleep"],
      `on · ${RESTORE} at the wake, 07:00`,
    ],
    [
      "awake without one",
      { ...WOKE, lighting: [] },
      ["In sleep mode", "OpenRGB", "Now"],
      "on · restored at the wake, 07:00",
    ],
    ["never used", {}, ["In sleep mode", "OpenRGB", "Now"], "on · untouched so far"],
  ])("lights, %s", (_name, raw, labels, now) => {
    const rows = lightRows(view(raw));
    expect(rows.map((row) => row.label)).toEqual(labels);
    expect(rows.find((row) => row.label === "Now")?.text).toBe(now);
    expect(rows.some((row) => row.text.startsWith(RESTORE))).toBe(false);
  });

  it("lights: setting off and OpenRGB missing say so, with no Now row", () => {
    const off = lightRows(view({ lights: { ...LIGHTS, enabled: false, openrgb_found: false } }));
    expect(off[0].text).toBe("left alone (Lights is Off in Settings)");
    expect(off[1]).toMatchObject({ isWarn: true });
    expect(off[1].text).toContain("not found at C:/Apps/OpenRGB/OpenRGB.exe");
    expect(off.map((row) => row.label)).not.toContain("Now");
    expect(lightRows(view({}))[1]).toMatchObject({
      text: "found · OpenRGB.exe",
      title: LIGHTS.openrgb_path,
    });
  });

  it("the Advanced lines", () => {
    const base = {
      stateFile: "",
      log: "",
      projectorMatch: "PROJ-1",
      projectorMatchFrom: "whiteboard.toml",
    };
    expect(
      advancedWords({ ...base, isAsleep: false, wakeAt: null, isKeeperRunning: false }),
    ).toMatchObject({
      wakeTask: "none · set when a sleep has a wake time",
      keeper: "not running (nothing to keep while awake)",
      projectorSource: "the whiteboard's display.name_match",
    });
    expect(
      advancedWords({ ...base, isAsleep: true, wakeAt: local(16, 7), isKeeperRunning: true }),
    ).toMatchObject({
      wakeTask: "set for 07:00 Wed 16 Dec · Signal sleep mode wake",
      keeper: "running · holds the PC awake and watches for input",
    });
  });
});
