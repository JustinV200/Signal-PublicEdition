// What a room's standing says in the head and the list, so the two agree (spec 4.1,
// contract Amendment 11).
import type { Iso, Standing } from "../../api/rooms";
import { formatWhen } from "../../time";
import type { MarkShape } from "../../ui";
import { MODE_NAMES } from "./roomWords";

export interface StandingWords {
  /** Null when the words carry their own `?`. */
  shape: MarkShape | null;
  /** The head's 600 line. */
  lead: string;
  /** What follows it; "" for none. */
  then: string;
  /** The list's word; "" for none. */
  flag: string;
}

const COPY_STAYS = "Your copy stays on this PC and can't be wiped. Nothing new arrives.";

/** `Removed`, `Removed · Mon 14:02`: the time only when the daemon knows it. */
function withTime(verb: string, at: Iso | null, now: number): string {
  return at ? `${verb} · ${formatWhen(at, now)}` : verb;
}

/**
 * The words for a standing; null when it is normal. For `left`, `then` says your copy stays:
 * a standing can't tell, so the caller must hide it when there is no copy.
 */
export function standingWords(standing: Standing, now: number): StandingWords | null {
  switch (standing.state) {
    case "normal":
      return null;
    case "no_link": {
      const when = standing.lastSynced ? formatWhen(standing.lastSynced, now) : "";
      return {
        shape: "half",
        lead: "Read-only: no link to any member",
        then: `waiting for P2P, retrying${when && ` · last synced ${when}`}`,
        flag: "no link",
      };
    }
    case "removed":
      return {
        shape: "square",
        lead: withTime("Removed", standing.at, now),
        then: COPY_STAYS,
        flag: "removed",
      };
    case "ended":
      return {
        shape: "square",
        lead: withTime("This room has ended", standing.at, now),
        then: COPY_STAYS,
        flag: "ended",
      };
    case "left":
      return {
        shape: "square",
        lead: "You left this room",
        then: "Your copy stays on this PC. Nothing new arrives.",
        flag: "left",
      };
    case "unknown":
      return {
        shape: null,
        lead: "? Couldn't check if you're still in this room",
        then: "",
        flag: "? couldn't check membership",
      };
    case "below_mode":
      return {
        shape: "half",
        lead: `You're still ${MODE_NAMES[standing.yourMode]} here`,
        then: "",
        flag: "",
      };
  }
}

/**
 * Which live facts a head or row may still show. Cut off, the online count and sync time are
 * stale; out of the room, or not known to be in it, your role is gone too.
 */
export function liveFacts(state: Standing["state"]): { presence: boolean; role: boolean } {
  switch (state) {
    case "no_link":
      return { presence: false, role: true };
    case "removed":
    case "ended":
    case "left":
    case "unknown":
      return { presence: false, role: false };
    default:
      return { presence: true, role: true };
  }
}

/** Why nothing can be written in a room with this standing; null when it can. */
export function writeBlock(standing: Standing): string | null {
  switch (standing.state) {
    case "no_link":
      return "Read-only: no link to any member";
    case "removed":
      return "You were removed from this room";
    case "ended":
      return "This room has ended";
    case "left":
      return "You left this room";
    case "unknown":
      return "Couldn't check if you're still in this room";
    default:
      return null;
  }
}
