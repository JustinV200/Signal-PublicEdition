// The times rooms screens word: last seen, last synced, an invite's expiry.
import type { Iso } from "../../api/rooms";
import { formatWhen, shortAge, toMs } from "../../time";

const MS_PER_MINUTE = 60_000;
const MS_PER_HOUR = 60 * MS_PER_MINUTE;
/** Past this a last-seen age reads in days. */
const LAST_SEEN_DAYS_FROM_MS = 48 * MS_PER_HOUR;

/** `last seen 2h`, `last seen 3d` from two days on; "" when unknown. */
export function lastSeenWords(lastSeen: Iso | null, now: number): string {
  const at = lastSeen === null ? 0 : toMs(lastSeen);
  if (at === 0) return "";
  const age = Math.max(0, now - at);
  if (age < LAST_SEEN_DAYS_FROM_MS) return `last seen ${shortAge(age)}`;
  return `last seen ${Math.floor(age / (24 * MS_PER_HOUR))}d`;
}

/** `synced 14:02`; "" when unknown. */
export function syncedWords(lastSynced: Iso | null, now: number): string {
  const when = lastSynced === null ? "" : formatWhen(lastSynced, now);
  return when && `synced ${when}`;
}

/** `expires in 20 h`, `expires in 12 min`, `expired`; "" when unknown. */
export function expiresWords(expiresAt: Iso, now: number): string {
  const at = toMs(expiresAt);
  if (at === 0) return "";
  const left = at - now;
  if (left <= 0) return "expired";
  if (left >= MS_PER_HOUR) return `expires in ${Math.floor(left / MS_PER_HOUR)} h`;
  return `expires in ${Math.max(1, Math.floor(left / MS_PER_MINUTE))} min`;
}
