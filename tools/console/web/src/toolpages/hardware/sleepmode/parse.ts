// Parses the Sleep mode provider's JSON (`view`, `advanced`) at the page's boundary. Every field is
// untrusted until it passes a check here: a bad list reads as empty, a bad time as null, a missing
// `lights` as "Lights On, OpenRGB not found". Text from the tool is only ever shown as text.
import { dictList, isDict, stringOr } from "../../../api";

/** One display the last sleep touched. */
export interface Screen {
  deviceName: string;
  /** The EDID name; empty when unknown. */
  friendlyName: string;
  method: string;
  detail: string;
  isProjector: boolean;
}

/** What the lighting setting and OpenRGB's exe say. */
export interface Lights {
  isEnabled: boolean;
  openrgbPath: string;
  isFound: boolean;
  configError: string | null;
}

/** The page's `view`: `sleepmode status --json` plus `lights`. */
export interface SleepData {
  isAsleep: boolean;
  since: string | null;
  wakeAt: string | null;
  wokeAt: string | null;
  wokeBy: string | null;
  isKeeperRunning: boolean;
  screens: Screen[];
  lighting: string[];
  notes: string[];
  lights: Lights;
}

/** The page's `advanced`: paths, the projector match and the last served wake state. */
export interface SleepAdvancedData {
  stateFile: string;
  log: string;
  projectorMatch: string;
  /** `whiteboard.toml` or `default`. */
  projectorMatchFrom: string;
  /** Null before the first view read. */
  isAsleep: boolean | null;
  wakeAt: string | null;
  isKeeperRunning: boolean | null;
}

/** A parseable time string, else null. */
function timeOrNull(value: unknown): string | null {
  return typeof value === "string" && Number.isFinite(Date.parse(value)) ? value : null;
}

function boolOrNull(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function stringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

function parseScreens(value: unknown): Screen[] {
  return dictList(value).map((m) => ({
    deviceName: stringOr(m.device_name, ""),
    friendlyName: stringOr(m.friendly_name, ""),
    method: stringOr(m.method, ""),
    detail: stringOr(m.detail, ""),
    isProjector: m.is_projector === true,
  }));
}

function parseLights(value: unknown): Lights {
  const raw = isDict(value) ? value : {};
  return {
    isEnabled: raw.enabled !== false,
    openrgbPath: stringOr(raw.openrgb_path, ""),
    isFound: raw.openrgb_found === true,
    configError: stringOr(raw.config_error, null),
  };
}

/** The view, or null when `raw` isn't an object. */
export function parseSleepView(raw: unknown): SleepData | null {
  if (!isDict(raw)) return null;
  return {
    isAsleep: raw.asleep === true,
    since: timeOrNull(raw.since),
    wakeAt: timeOrNull(raw.wake_at),
    wokeAt: timeOrNull(raw.woke_at),
    wokeBy: stringOr(raw.woke_by, null),
    isKeeperRunning: raw.keeper_running === true,
    screens: parseScreens(raw.monitors),
    lighting: stringList(raw.lighting),
    notes: stringList(raw.notes),
    lights: parseLights(raw.lights),
  };
}

/** The advanced part, or null when `raw` isn't an object. */
export function parseSleepAdvanced(raw: unknown): SleepAdvancedData | null {
  if (!isDict(raw)) return null;
  return {
    stateFile: stringOr(raw.state_file, ""),
    log: stringOr(raw.log, ""),
    projectorMatch: stringOr(raw.projector_match, ""),
    projectorMatchFrom: stringOr(raw.projector_match_from, "default"),
    isAsleep: boolOrNull(raw.asleep),
    wakeAt: timeOrNull(raw.wake_at),
    isKeeperRunning: boolOrNull(raw.keeper_running),
  };
}
