// The room agent's commands as menu rows, each off with the reason it can't run now. Pure.
import type { CommandRow } from "../../../../../api";
import type { ButtonReasons } from "../../../../../rooms/agent";
import { NOT_BUILT_WORDS } from "../../../../../rooms";

const NO_AGENT = "No room agent in this room";
const NO_SETTINGS = "Owner, managers or settings grant only";

export interface CommandFacts {
  /** A room, not a DM, whose mode has an agent. */
  hasAgent: boolean;
  /** Why the agent panel's Compact and Clear are off; unused without an agent. */
  reasons: ButtonReasons;
  canSettings: boolean;
}

/** @returns the six room commands; a row is supported when it has no reason. */
export function commandRows({ hasAgent, reasons, canSettings }: CommandFacts): CommandRow[] {
  const table: [string, string, string | null][] = [
    ["compact", "Shorten what the room agent sees. Nothing is deleted.", reasons.compact],
    ["clear", "Archive the thread and start fresh, for everyone", reasons.clear],
    ["model", "Change the room agent's model", canSettings ? null : NO_SETTINGS],
    ["stop", "Stop your ask", NOT_BUILT_WORDS],
    ["context", "How full the thread is", NOT_BUILT_WORDS],
    ["cost", "What it has cost", NOT_BUILT_WORDS],
  ];
  return table.map(([name, description, off]) => {
    const reason = hasAgent ? (off ?? "") : NO_AGENT;
    return {
      name,
      kind: "session",
      description,
      summary: "",
      summaryFromDescription: false,
      aliases: [],
      source: null,
      path: null,
      unique: true,
      supported: reason === "",
      reason,
    };
  });
}
