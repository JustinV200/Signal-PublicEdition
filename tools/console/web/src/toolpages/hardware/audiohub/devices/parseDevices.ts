// Parses the Audio hub's device list (GET /api/tools/audiohub/devices) at the page's
// boundary. The route answers a page part, `{ok, data}` or `{ok: false, error, fix?}`, so
// the part's shape goes through the api's page-read parser (the same failure words as any
// page part), then the data is checked defensively: a malformed device is dropped and a
// missing `configured.<kind>` reads as auto with nothing resolved.
import { dictList, isDict, numberOrNull, parsePageRead, stringOr } from "../../../../api";
import type { PagePart } from "../../../../api";

/** A device as the hub resolved it. */
export interface Resolution {
  index: number;
  name: string;
  hostapi: string;
}

/** One listed audio device. */
export interface DeviceInfo extends Resolution {
  kind: "in" | "out" | "in/out";
  defaultInput: boolean;
  defaultOutput: boolean;
  /** `bluetooth` or `hands-free`; null for neither. */
  hint: string | null;
}

/** What one configured device (the microphone or the speaker) resolves to now. */
export interface Configured {
  /** The saved value: `auto`, a device name or part of one, or an index as text. */
  spec: string;
  isAuto: boolean;
  resolved: Resolution | null;
  systemDefault: boolean;
  /** Why the saved spec matched nothing; null when it did. */
  error: string | null;
  /** What auto picks instead; null means the system default. */
  fallback: Resolution | null;
}

/** `audiohub devices --json`, as the page reads it. */
export interface DevicesReport {
  devices: DeviceInfo[];
  input: Configured;
  output: Configured;
  bluetoothHint: boolean;
}

const KINDS = ["in", "out", "in/out"] as const;
const AUTO = "auto";

function parseResolution(raw: unknown): Resolution | null {
  if (!isDict(raw)) return null;
  const index = numberOrNull(raw.index);
  const name = stringOr(raw.name, "");
  if (index === null || !name) return null;
  return { index, name, hostapi: stringOr(raw.hostapi, "") };
}

function parseDevice(raw: Record<string, unknown>): DeviceInfo | null {
  const base = parseResolution(raw);
  const kind = KINDS.find((candidate) => candidate === raw.kind);
  if (!base || !kind) return null;
  return {
    ...base,
    kind,
    defaultInput: raw.default_input === true,
    defaultOutput: raw.default_output === true,
    hint: stringOr(raw.hint, null),
  };
}

function parseConfigured(raw: unknown): Configured {
  const dict = isDict(raw) ? raw : {};
  const spec = typeof dict.spec === "number" ? String(dict.spec) : stringOr(dict.spec, AUTO);
  return {
    spec,
    isAuto: dict.is_auto === true || (dict.is_auto === undefined && spec === AUTO),
    resolved: parseResolution(dict.resolved),
    systemDefault: dict.system_default === true,
    error: stringOr(dict.error, null),
    fallback: parseResolution(dict.fallback),
  };
}

/** The report from the part's data; throws when it isn't an object (the part then fails). */
export function parseDevicesReport(raw: unknown): DevicesReport {
  if (!isDict(raw)) throw new Error("the console sent a device list it couldn't read");
  const configured = isDict(raw.configured) ? raw.configured : {};
  return {
    devices: dictList(raw.devices).flatMap((device) => parseDevice(device) ?? []),
    input: parseConfigured(configured.input),
    output: parseConfigured(configured.output),
    bluetoothHint: raw.bluetooth_hint === true,
  };
}

/** The route's reply as a part: the report, or why there is none. */
export function parseDevicesRead(raw: unknown): PagePart<DevicesReport> {
  // `parsePageRead` already turns a malformed or failed part into plain words.
  const part = parsePageRead({ view: raw }).view;
  if (!part || !part.ok)
    return part ?? { ok: false, error: { error: "no reply", fix: "", command: "" } };
  try {
    return { ok: true, data: parseDevicesReport(part.data) };
  } catch (failure) {
    const error = failure instanceof Error ? failure.message : String(failure);
    return { ok: false, error: { error, fix: "", command: "" } };
  }
}
