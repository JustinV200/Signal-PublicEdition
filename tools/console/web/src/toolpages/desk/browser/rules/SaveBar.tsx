// The save bar under the rules editor: how many edits are unsaved, Save and Discard, the words
// for a save that is waiting on the desktop dialog or has finished, and when each kind of change
// takes effect. Save only proposes: the tool asks on this PC when a change lets the browser do more.
import { Button } from "../../../../ui";
import styles from "./rules.module.css";
import type { RulesState } from "./useRules";

const SAVE_NOTE =
  "Saving asks on this PC's desktop when a change lets the browser do more: a new site, All sites, an ask turned off, a pattern removed or a trusted chat site. Stricter changes save at once.";
const WAITING_WORDS =
  "Saving… if a change lets the browser do more, answer the dialog on this PC (it counts as Deny after 120 s).";
const APPLIES_WORDS =
  "Ask rules apply at Claude's next browser action. Site access and the dialog wait apply when the browser tool next starts (a new Claude Code session, or reconnect it with /mcp).";

/** Save, Discard and the result words. */
export function SaveBar({ state }: { state: RulesState }) {
  const { isChanged, edits, isLocked } = state;
  const lock = isLocked && !state.isWaiting ? "Reading the rules…" : undefined;
  return (
    <div className={styles.saveBar}>
      <span className={styles.buttons}>
        {isChanged && (
          <>
            <span className={styles.edits}>
              {edits} {edits === 1 ? "change" : "changes"} not saved
            </span>
            <Button
              primary
              pending={state.isWaiting}
              quietReason={lock}
              onClick={() => void state.save()}
            >
              Save
            </Button>
            <Button
              quietReason={lock ?? (state.isWaiting ? "Waiting for the dialog" : undefined)}
              onClick={state.discard}
            >
              Discard
            </Button>
          </>
        )}
        <span role="status" className={styles.status}>
          {state.isWaiting ? WAITING_WORDS : state.result}
        </span>
      </span>
      {isChanged && <p className={styles.quiet}>{SAVE_NOTE}</p>}
      {state.read?.isEditable && <p className={styles.quiet}>{APPLIES_WORDS}</p>}
    </div>
  );
}
