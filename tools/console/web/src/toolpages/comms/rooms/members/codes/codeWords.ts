// A join code's words. Pure. A listed code is only ever its public half.
import type { JoinCode } from "../../../../../api/rooms";
import { toMs } from "../../../../../time";

const MS_PER_MINUTE = 60_000;
const MINUTES_PER_HOUR = 60;
const HIDDEN_HALF = "······";

/** `23 h 12 min left`; null once it is over (the row goes). Unknown is never "over". */
export function timeLeft(expiresAt: string, now: number): string | null {
  const at = toMs(expiresAt);
  if (at === 0) return "? couldn't check when it expires";
  const left = at - now;
  if (left <= 0) return null;
  if (left < MS_PER_MINUTE) return "under a minute left";
  const minutes = Math.floor(left / MS_PER_MINUTE);
  const hours = Math.floor(minutes / MINUTES_PER_HOUR);
  if (hours === 0) return `${minutes} min left`;
  return `${hours} h ${minutes % MINUTES_PER_HOUR} min left`;
}

/** `R4T9P-······`, never the secret half. */
export function maskedCode(code: Pick<JoinCode, "publicPart">): string {
  // Cut at the dash in case a whole code were ever sent as the public part.
  const open = code.publicPart?.split("-")[0];
  return open ? `${open}-${HIDDEN_HALF}` : "made on another PC";
}

/** What `Revoke` asks first. */
export function revokeQuestion(code: Pick<JoinCode, "publicPart">): string {
  const which = code.publicPart?.split("-")[0] || "this code";
  return `Revoke ${which}? Anyone who hasn't joined with it can't use it now.`;
}
