// Home tree's state sentences (ds1 4.2): reading, no agents yet, and can't read (the console
// server or the sessions daemon isn't answering). Pure, so it is tested without a page.
import type { AppState } from "../../../state";

export const READING = "Reading the agent tree…";
export const NO_AGENTS = "No agents yet. Start main with the Start button.";
export const CANT_READ_CONSOLE =
  "Can't read the agent tree: the console server isn't answering. Retrying.";
export const CANT_READ_DAEMON =
  "Can't read the agent tree: the sessions daemon isn't answering. Retrying.";

/** The sentence in place of the tree; null when the tree's rows show. */
export function treeWords({
  agents,
  connection,
}: Pick<AppState, "agents" | "connection">): string | null {
  const { tree, daemonUp } = agents;
  if (tree === null && connection.status === "offline") return CANT_READ_CONSOLE;
  // A tree read before the daemon stopped is stale: its states would mislead.
  if (daemonUp === false) return CANT_READ_DAEMON;
  if (tree === null) return READING;
  return tree.main === null && tree.managers.length === 0 ? NO_AGENTS : null;
}
