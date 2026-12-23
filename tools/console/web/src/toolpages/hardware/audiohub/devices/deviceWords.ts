// The words of the Audio hub's two device picks (ds6 spec 1). Pure.
import type { Configured, DeviceInfo, DevicesReport } from "./parseDevices";

export type PickKind = "input" | "output";

/** One `<option>`: the value saved and the words shown. */
export interface DeviceOption {
  value: string;
  label: string;
}

/** The `now:` line under a pick and what comes with it. */
export interface NowWords {
  line: string;
  /** True for the `✗ "<name>" not found` line (drawn in the error style with a cross). */
  isError: boolean;
  /** `Voice falls back to auto: …`; "" when there is nothing to fall back from. */
  fallback: string;
}

export const AUTO_VALUE = "auto";
const AUTO_LABEL = "Auto: the last-connected headset, else the system default";

/** The device words after the host API: `default input`, `bluetooth`, `hands-free`. */
function markers(device: DeviceInfo, kind: PickKind): string[] {
  const isDefault = kind === "input" ? device.defaultInput : device.defaultOutput;
  return [isDefault ? `default ${kind}` : "", device.hint ?? ""].filter(Boolean);
}

function optionFor(device: DeviceInfo, kind: PickKind): DeviceOption {
  const words = [device.name, device.hostapi, ...markers(device, kind)].filter(Boolean);
  return { value: device.name, label: words.join(" · ") };
}

/**
 * The options of one pick: auto first, then one per device name of that kind (the first
 * listed, which is WASAPI, since the same endpoint shows under two host APIs), then the saved
 * value when it is neither (a part of a name, an index, a device that isn't there).
 */
export function deviceOptions(report: DevicesReport, kind: PickKind): DeviceOption[] {
  const wanted = kind === "input" ? "in" : "out";
  const seen = new Set<string>();
  const options: DeviceOption[] = [{ value: AUTO_VALUE, label: AUTO_LABEL }];
  for (const device of report.devices) {
    if (!device.kind.includes(wanted) || seen.has(device.name)) continue;
    seen.add(device.name);
    options.push(optionFor(device, kind));
  }
  const saved = report[kind];
  if (saved.spec !== AUTO_VALUE && !seen.has(saved.spec)) {
    const words = saved.error ? "saved, not found" : "saved";
    options.push({ value: saved.spec, label: `"${saved.spec}" (${words})` });
  }
  return options;
}

const describe = (device: { index: number; name: string; hostapi: string }) =>
  `${device.index} ${device.name} (${device.hostapi})`;

/** What `configured` resolves to now, in words. */
export function nowWords(configured: Configured): NowWords {
  if (configured.error) {
    const { fallback } = configured;
    return {
      line: `"${configured.spec}" not found`,
      isError: true,
      fallback: `Voice falls back to auto: ${fallback ? describe(fallback) : "the system default"}`,
    };
  }
  const { resolved } = configured;
  if (!resolved) return { line: "now: the system default", isError: false, fallback: "" };
  const suffix = configured.isAuto ? " · last-connected headset" : "";
  return { line: `now: ${describe(resolved)}${suffix}`, isError: false, fallback: "" };
}
