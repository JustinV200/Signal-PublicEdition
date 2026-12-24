// The Fleet page's words, pure: the tab's, the summary line, each device's system and state, and
// the paired phones' days. Times come in as text or epoch seconds and `now` as a parameter.
import { toMs } from "../../../time";
import type { FleetDevice, FleetViewData, PairedPhone } from "./parse";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MS_PER_DAY = 86_400_000;
const MS_PER_SECOND = 1000;
// Tailscale's OS words (lower case) in the owner's.
const SYSTEM_WORDS: Record<string, string> = {
  windows: "Windows",
  linux: "Linux",
  macos: "macOS",
  android: "Android",
  ios: "iPhone or iPad",
};

/** The device's system in plain words; anything unlisted as Tailscale gave it. */
export function systemWords(system: string): string {
  return SYSTEM_WORDS[system.toLowerCase()] ?? (system || "unknown system");
}

/** `last seen 18 Dec` (`18 Dec 2025` from another year), or `last seen not known`. */
export function lastSeenWords(lastSeen: string | null, now: number = Date.now()): string {
  if (lastSeen === null) return "last seen not known";
  const date = new Date(toMs(lastSeen));
  const year = date.getFullYear() === new Date(now).getFullYear() ? "" : ` ${date.getFullYear()}`;
  return `last seen ${date.getDate()} ${MONTHS[date.getMonth()]}${year}`;
}

/** How many devices are online, and the count of all of them. */
export function counts(devices: readonly FleetDevice[]): { online: number; total: number } {
  return { online: devices.filter((device) => device.isOnline).length, total: devices.length };
}

/** `3 of 5 online`. */
export function summaryWords(devices: readonly FleetDevice[]): string {
  const { online, total } = counts(devices);
  return `${online} of ${total} online`;
}

/** The tab's words: `3 online`, or "" when none is (or nothing was read). */
export function fleetTabWords(view: FleetViewData | null): string {
  const online = view ? counts(view.devices).online : 0;
  return online > 0 ? `${online} online` : "";
}

/** Whether this PC is the only device listed. */
export function isOnlyThisPc(devices: readonly FleetDevice[]): boolean {
  return devices.length > 0 && devices.every((device) => device.isThisPc);
}

function localDay(ms: number): number {
  const date = new Date(ms);
  return Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / MS_PER_DAY;
}

/** `today`, `yesterday` or `3 days ago`, in local calendar days (the day, never a time). */
export function daysAgoWords(epochSeconds: number, now: number): string {
  const days = localDay(now) - localDay(epochSeconds * MS_PER_SECOND);
  if (days <= 0) return "today";
  return days === 1 ? "yesterday" : `${days} days ago`;
}

/** `paired 3 days ago · last used today` for one paired phone. */
export function pairedWords(phone: PairedPhone, now: number): string {
  return `paired ${daysAgoWords(phone.pairedAt, now)} · last used ${daysAgoWords(phone.lastUsedAt, now)}`;
}
