// Whether main, the Signal agent the console talks to, is up: missing from the
// daemon's tree, not running (stopped, error, or its process gone), or
// running. The header, Home and the setup hand-off all read it
// from here, so they never disagree about it. Sending doesn't depend on it:
// a send through the daemon starts main when it isn't running.
import type { AgentNode } from "../api";

/** `none`: no main in the tree (or no tree yet); `closed`: main isn't running; `linked`: it is. */
export type ClaudeLink = "none" | "closed" | "linked";

/** The note after a copy of something to paste into Claude Code (a hand-off). */
export const PASTE_INTO_CLAUDE_NOTE = "Copied. Paste it into Claude Code in this folder.";

/** The link state of main's tree node (null: main isn't in the tree). */
export function claudeLink(main: AgentNode | null): ClaudeLink {
  if (!main) return "none";
  const isDown = main.state === "stopped" || main.state === "error" || !main.isLive;
  return isDown ? "closed" : "linked";
}
