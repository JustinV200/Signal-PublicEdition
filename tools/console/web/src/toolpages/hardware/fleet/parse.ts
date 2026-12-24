// Parses the Fleet provider's JSON (`view`) at the page's boundary. Every field is untrusted until
// it passes a check here: a junk device is dropped, a bad time reads as unknown, and a missing
// `phone_access` reads as unread, never as a throw. Names come from the owner's own tailnet but
// are still only ever shown as text.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";

/** One device the owner's Tailscale login lists. */
export interface FleetDevice {
  name: string;
  /** Tailscale's OS word (`windows`, `android`), "" when it gave none. */
  system: string;
  isOnline: boolean;
  /** An ISO time, or null when Tailscale doesn't know. */
  lastSeen: string | null;
  isThisPc: boolean;
  isPhone: boolean;
}

/** A phone paired with this console. Times are epoch seconds; last used is a day, not a moment. */
export interface PairedPhone {
  label: string;
  pairedAt: number;
  lastUsedAt: number;
}

/** What the phone door says: off, on with its phones, or why it couldn't be read. */
export type PhoneAccess =
  { kind: "off" } | { kind: "on"; phones: PairedPhone[] } | { kind: "error"; words: string };

/** The page's `view`. */
export interface FleetViewData {
  devices: FleetDevice[];
  phoneAccess: PhoneAccess;
}

const UNREAD = "Phone access wasn't read.";

function timeOrNull(value: unknown): string | null {
  return typeof value === "string" && Number.isFinite(Date.parse(value)) ? value : null;
}

function parseDevices(value: unknown): FleetDevice[] {
  return dictList(value)
    .filter((row) => typeof row.name === "string" && row.name.trim() !== "")
    .map((row) => ({
      name: stringOr(row.name, ""),
      system: stringOr(row.os, ""),
      isOnline: row.online === true,
      lastSeen: timeOrNull(row.last_seen),
      isThisPc: row.this_pc === true,
      isPhone: row.phone === true,
    }));
}

function parsePhones(value: unknown): PairedPhone[] {
  return dictList(value).flatMap((row) => {
    const pairedAt = numberOrNull(row.paired_at);
    const lastUsedAt = numberOrNull(row.last_used_at);
    const label = stringOr(row.label, "");
    if (!label || pairedAt === null || lastUsedAt === null) return [];
    return [{ label, pairedAt, lastUsedAt }];
  });
}

function parsePhoneAccess(raw: unknown): PhoneAccess {
  if (!isDict(raw)) return { kind: "error", words: UNREAD };
  if (typeof raw.error === "string") return { kind: "error", words: raw.error };
  if (raw.on === false) return { kind: "off" };
  if (raw.on === true) return { kind: "on", phones: parsePhones(raw.phones) };
  return { kind: "error", words: UNREAD };
}

/** The view, or null when `raw` isn't an object with a device list. */
export function parseFleetView(raw: unknown): FleetViewData | null {
  if (!isDict(raw) || !Array.isArray(raw.devices)) return null;
  return { devices: parseDevices(raw.devices), phoneAccess: parsePhoneAccess(raw.phone_access) };
}
