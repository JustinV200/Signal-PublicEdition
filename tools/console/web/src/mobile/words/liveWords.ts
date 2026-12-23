// The phone page's two status lines in words, each with a shape: how the
// page's link to the PC is (connected, connecting, gone quiet, unreachable)
// and what Claude is doing (working 0:42, idle, no session, closed). Shared by
// the top lines and Home's CLAUDE row. Colour never carries any of it.
import { isStreamStale } from "../../api";
import { claudeLink } from "../../state";
import type { AppState } from "../../state";
import { LAST_KNOWN, turnWords } from "../../status";
import { shortAge } from "../../time";
import type { MarkShape } from "../../ui";

const MS_PER_SECOND = 1000;

/** A status line: its words, and the shape before them (null: the words alone, as a clock). */
export interface LiveWords {
  text: string;
  shape: MarkShape | null;
}

/** The PC link's line, and whether Refresh belongs beside it. */
export interface PcWords extends LiveWords {
  /** The data on screen may be old: gone quiet or unreachable. */
  isStale: boolean;
}

/** The page's link to the PC at `now` (epoch ms). */
export function pcWords(state: AppState, now: number): PcWords {
  const { connection, server, syncedAt } = state;
  if (connection.status === "offline") {
    const seconds = Math.max(0, Math.ceil((connection.retryAt - now) / MS_PER_SECOND));
    // The `!` mark is text, as on the tasks that need the owner: no drawn shape says "warning".
    return {
      text: `! Can't reach the PC · trying again in ${seconds} s`,
      shape: null,
      isStale: true,
    };
  }
  if (!server) return { text: "Connecting to the PC…", shape: "half", isStale: false };
  if (isStreamStale(syncedAt, now)) {
    const age = syncedAt === null ? "a while" : shortAge(Math.max(0, now - syncedAt));
    return { text: `No update for ${age}`, shape: "ring", isStale: true };
  }
  return { text: "Connected to the PC", shape: "disc", isStale: false };
}

/** Claude's line, and the same without the `Claude · ` lead (Home's CLAUDE row). */
export interface ClaudeWords extends LiveWords {
  short: string;
}

/**
 * Claude's state at `now`: `Claude · working 0:42`, `Claude · idle`,
 * `No Claude session` or `Claude session closed`, ending `(last known)` while
 * the PC link is stale.
 */
export function claudeWords(state: AppState, now: number): ClaudeWords {
  const { server } = state;
  if (!server) return { text: "Claude · not known yet", short: "not known yet", shape: null };
  const suffix = pcWords(state, now).isStale ? LAST_KNOWN : "";
  const main = state.agents.tree?.main ?? null;
  const link = claudeLink(main);
  if (link !== "linked" || !main) {
    const text = `${link === "none" ? "No Claude session" : "Claude session closed"}${suffix}`;
    return { text, short: text, shape: "ring" };
  }
  const turn = `${turnWords(main, state.busySince, now)}${suffix}`;
  return { text: `Claude · ${turn}`, short: turn, shape: null };
}
