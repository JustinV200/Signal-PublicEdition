// The device picks' words: the options (deduplicated by name, kind-filtered, with the saved value
// kept) and the `now:` lines, including a missing device and what Voice falls back to.
import { describe, expect, it } from "vitest";
import {
  deviceOptions,
  nowWords,
} from "../../../../src/toolpages/hardware/audiohub/devices/deviceWords";
import { parseDevicesRead } from "../../../../src/toolpages/hardware/audiohub/devices/parseDevices";
import type { Configured } from "../../../../src/toolpages/hardware/audiohub/devices/parseDevices";

const HEADSET = { index: 5, name: "Headset (AH-100)", hostapi: "Windows WASAPI" };
const DEVICES = [
  { ...HEADSET, kind: "in/out", default_input: true, default_output: false, hint: "hands-free" },
  { ...HEADSET, index: 9, hostapi: "MME", kind: "in/out" },
  { index: 7, name: "Line in", hostapi: "MME", kind: "in" },
  { index: 8, name: "Speakers", hostapi: "MME", kind: "out", default_output: true },
];
const AUTO = { spec: "auto", is_auto: true, resolved: HEADSET, system_default: false };

function report(configured: Record<string, unknown>) {
  const part = parseDevicesRead({
    ok: true,
    data: { devices: DEVICES, configured, bluetooth_hint: false },
  });
  if (!part.ok) throw new Error("report should parse");
  return part.data;
}

describe("device options", () => {
  it("dedupes by name keeping WASAPI, filters by kind and keeps a saved value", () => {
    const options = deviceOptions(report({ input: AUTO, output: AUTO }), "input");
    expect(options.map((o) => o.value)).toEqual(["auto", "Headset (AH-100)", "Line in"]);
    expect(options[1].label).toBe("Headset (AH-100) · Windows WASAPI · default input · hands-free");
    expect(
      deviceOptions(report({ input: AUTO, output: AUTO }), "output").map((o) => o.value),
    ).toEqual(["auto", "Headset (AH-100)", "Speakers"]);
    const saved = { ...AUTO, spec: "Head", is_auto: false };
    expect(deviceOptions(report({ input: saved, output: AUTO }), "input").at(-1)?.label).toBe(
      '"Head" (saved)',
    );
    const gone = {
      spec: "old",
      is_auto: false,
      resolved: null,
      error: "no device",
      fallback: null,
    };
    expect(deviceOptions(report({ input: gone, output: AUTO }), "input").at(-1)?.label).toBe(
      '"old" (saved, not found)',
    );
  });
});

describe("now lines", () => {
  const configured = (extra: Record<string, unknown>): Configured =>
    report({ input: { ...AUTO, ...extra }, output: AUTO }).input;

  it.each([
    [{}, "now: 5 Headset (AH-100) (Windows WASAPI) · last-connected headset", false, ""],
    [{ resolved: null, system_default: true }, "now: the system default", false, ""],
    [{ spec: "Head", is_auto: false }, "now: 5 Headset (AH-100) (Windows WASAPI)", false, ""],
    [
      { spec: "old", is_auto: false, resolved: null, error: "x", fallback: HEADSET },
      '"old" not found',
      true,
      "Voice falls back to auto: 5 Headset (AH-100) (Windows WASAPI)",
    ],
    [
      { spec: "old", is_auto: false, resolved: null, error: "x", fallback: null },
      '"old" not found',
      true,
      "Voice falls back to auto: the system default",
    ],
  ])("%j", (extra, line, isError, fallback) => {
    expect(nowWords(configured(extra))).toEqual({ line, isError, fallback });
  });
});
