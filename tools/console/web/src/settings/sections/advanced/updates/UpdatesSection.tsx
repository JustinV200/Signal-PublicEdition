// Settings > Advanced: the UPDATES group, public edition only (the card is absent while the
// store holds no update status, as in a copy without the update route). The status in
// words with a mark (never colour alone), a note when the update will commit
// the owner's edits first, then the buttons: Check now, Update (state
// available) or Hand to Claude (state needs Claude: the server's prompt, sent
// to the linked session or copied), and Undo last update (after a y / n). An
// update or undo streams its steps into the setup runner's live log. Every
// finished check, update or undo re-reads the status.
import { useStore } from "../../../../state";
import { Mark } from "../../../../ui";
import { hasRunFailed, OutputLog } from "../../../../views/setup";
import { InlineConfirm, Section, sectionStyles } from "../../../../settingskit";
import styles from "./updates.module.css";
import { UpdateButtons } from "./UpdateButtons";
import { savesEditsNote, updateLook } from "./updateWords";
import { useUpdateActions } from "./useUpdateActions";
import { useUpdatePrompt } from "./useUpdatePrompt";

const UNDO_QUESTION = "Undo the last update? Your own edits stay.";
const WHAT = { apply: "Signal update", undo: "Undo of the Signal update" } as const;

/** The Updates card; nothing while the store holds no update status. */
export function UpdatesSection() {
  const { updates } = useStore().state;
  const actions = useUpdateActions();
  const { stream } = actions;
  const needsClaude = updates?.state === "needs_claude";
  // The server's merge prompt fits only a clash; a failed post-step keeps OutputLog's log-based hand-off.
  const { prompt, error: promptError } = useUpdatePrompt(needsClaude, updates?.checkedAt ?? null);
  if (!updates) return null;

  const look = updateLook(updates);
  const note = savesEditsNote(updates);
  const isBusy = updates.running || stream.running;
  // Hidden while a failed run shows its own hand-off under the log.
  const showHandOff = needsClaude && !(!stream.running && hasRunFailed(stream)) && !isBusy;
  return (
    <Section title="Updates">
      <div role="status" className={styles.updateStatus}>
        <Mark shape={look.mark} /> {look.words}
      </div>
      {note && <div className={sectionStyles.meta}>{note}</div>}
      {updates.running && !stream.running && (
        <div className={sectionStyles.meta}>
          An update is running; this page reads it when it ends.
        </div>
      )}
      {!isBusy && updates.lastResult && (
        <div className={sectionStyles.meta}>{updates.lastResult}</div>
      )}
      {actions.isAsking ? (
        <InlineConfirm question={UNDO_QUESTION} onAnswer={actions.answerUndo} />
      ) : (
        <UpdateButtons
          isAvailable={updates.state === "available"}
          canUndo={updates.canUndo}
          isBusy={isBusy}
          isChecking={actions.isChecking}
          handOffPrompt={showHandOff ? prompt : null}
          onUpdate={() => void actions.start("apply")}
          onCheck={() => void actions.check()}
          onUndo={actions.askUndo}
        />
      )}
      {showHandOff && promptError && (
        <div className={sectionStyles.meta}>
          Couldn't read the hand-off for Claude: {promptError}
        </div>
      )}
      {actions.checkError && (
        <div className={sectionStyles.meta}>Couldn't check: {actions.checkError}</div>
      )}
      <OutputLog
        run={stream}
        what={WHAT[actions.lastRun]}
        handOffText={needsClaude ? (prompt ?? undefined) : undefined}
      />
    </Section>
  );
}
