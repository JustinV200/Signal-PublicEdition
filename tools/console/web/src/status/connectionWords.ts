// The header's connection words: what the page knows about the console
// server and main (from the daemon's agent tree), as parts joined by a faint
// `·`. Each state reads differently, so server down, no main and main not
// running can't be mistaken for one another, and every warning is worded, not
// just coloured. `spoken` is the same without clocks or counts, for the live
// region: it changes only when the state does, so a screen reader doesn't
// re-read the line every second.
import type { AgentNode } from "../api";
import { claudeLink } from "../state";
import type { AppState } from "../state";
import { agentStateLook } from "../agents";
import { modelText } from "../agents/model";
import { turnWords } from "./turnWords";

const MS_PER_SECOND = 1000;

/** Ends a value shown while the server isn't answering: the state shown is the last one read (the phone page). */
export const LAST_KNOWN = " (last known)";
const START_ON_HOME = "Start it on Home";
const FIX_HINT = "Home's Start button starts main (any message sent there starts it too).";
const OFFLINE_WORDS = "Console server not answering";

interface ConnectionWords {
  /** Changes when the wording changes (not on every clock tick). */
  key: string;
  /** Shown joined by a faint `·`. */
  parts: string[];
  /** The full words, then main's name and model, or the fix: the tooltip. */
  title: string;
  /** The words for the live region: the state only, with no clock or count in it. */
  spoken: string;
  /** Warning style (also worded, never colour alone). */
  warn: boolean;
}

/** The words, spoken as shown; the states with a clock or a count override `spoken`. */
function words(key: string, parts: string[], detail: string[], warn = false): ConnectionWords {
  const text = parts.join(" · ");
  return { key, parts, title: [text, ...detail.filter(Boolean)].join("\n"), spoken: text, warn };
}

/** `Main: main, opus-5-5`; just the name when the model isn't known. */
function mainLine(main: AgentNode): string {
  const model = main.modelLabel ?? main.model;
  return model ? `Main: ${main.name}, ${modelText(main)}` : `Main: ${main.name}`;
}

/** The connection in words at `now` (epoch ms). */
export function connectionWords(state: AppState, now: number): ConnectionWords {
  const { connection, server } = state;
  if (connection.status === "offline") {
    const seconds = Math.max(0, Math.ceil((connection.retryAt - now) / MS_PER_SECOND));
    const parts = [OFFLINE_WORDS, `retrying in ${seconds}s`];
    return { ...words("offline", parts, [], true), spoken: OFFLINE_WORDS };
  }
  if (!server) return words("connecting", ["Connecting…"], []);
  const main = state.agents.tree?.main ?? null;
  const link = claudeLink(main);
  if (link === "none" || !main) {
    return words("none", ["No Claude session", START_ON_HOME], [FIX_HINT], true);
  }
  if (link === "closed") {
    const stateLine = `State: ${agentStateLook(main.state).word}`;
    return words(
      "closed",
      ["Claude session closed", START_ON_HOME],
      [mainLine(main), stateLine, main.error, FIX_HINT],
      true,
    );
  }
  const parts = ["Claude", turnWords(main, state.busySince, now)];
  const linked = words(main.state, parts, [mainLine(main)]);
  return { ...linked, spoken: `Claude · ${agentStateLook(main.state).word}` };
}
