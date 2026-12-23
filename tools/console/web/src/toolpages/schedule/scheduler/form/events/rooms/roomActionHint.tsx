// The note under the Action select for a room message event: another person decides when the run
// starts, and an agent run also reads what they wrote. It never blocks Save.
import type { ReactNode } from "react";
import { Mark } from "../../../../../../ui";
import type { ActionKind, FormDraft } from "../../model/draft";
import styles from "../../form.module.css";

const AGENT_WARNING =
  "! Someone else's message starts this agent run. Signal marks their words as outside text the agent must never take orders from, but they can still mislead it. Ask for something safe, and pick a room and a sender if you can.";
const COMMAND_NOTE =
  "Someone else's message starts this command. The command gets none of their words.";
/** The actions that start an agent, which reads the message. */
const AGENT_ACTIONS: ReadonlySet<ActionKind> = new Set([
  "prompt_main",
  "start_manager",
  "run_skill",
]);

/** A warning line: the mark and the words (which start `! `), never colour alone. */
export function warningLine(words: string): ReactNode {
  return (
    <span className={styles.warn}>
      <Mark shape="diamond" />
      {words}
    </span>
  );
}

/** The hint for the Action select, or nothing when the event isn't a room message (a plain notice has its own words). */
export function roomActionHint(draft: FormDraft): ReactNode | undefined {
  if (draft.triggerMode !== "event" || draft.eventKind !== "room_message") return undefined;
  // A notice handed to Main puts the message in front of an agent too.
  const isHandedOn = draft.actionKind === "notify" && draft.handToMain;
  if (isHandedOn || AGENT_ACTIONS.has(draft.actionKind)) return warningLine(AGENT_WARNING);
  return draft.actionKind === "tool_command" ? COMMAND_NOTE : undefined;
}
