// Allowed commands (ds7 6): the state line, its explanation, the list, the add/edit form and the
// buttons. Approve (or Review and approve) sends the list as it stands; any change to the list
// shows Save list and Discard. Every write goes through the desktop dialog (`useCommands`).
import { useState } from "react";
import { Button, Mark } from "../../../../ui";
import { WAITING_WORDS } from "./approveWords";
import { CommandForm } from "./CommandForm";
import { CommandRow, LOCKED_WORDS } from "./CommandRow";
import { explainWords, rowsOf, stateLine, withEntry, withoutEntry } from "./commandsModel";
import type { AdvancedView } from "./commandsModel";
import { useCommands } from "./useCommands";
import styles from "./advanced.module.css";

const SAVE_NOTE = "Saving asks on this PC's desktop; Allow there records the new list as approved.";
const TONE_CLASS = { ok: styles.toneOk, warn: styles.toneWarn, error: styles.toneError };

/** The form's target: a new entry, or the named one. */
type FormTarget = { kind: "add" } | { kind: "edit"; name: string } | null;

/** The Allowed commands block for the provider's read `initial`. */
export function CommandsBlock({ initial }: { initial: AdvancedView }) {
  const list = useCommands(initial);
  const [form, setForm] = useState<FormTarget>(null);
  const { view, draft } = list;
  const line = stateLine(view);
  const approveWords = view.state === "changed" ? "Review and approve" : "Approve this list";
  const isApprovable =
    (view.state === "notApproved" || view.state === "changed") && !list.isChanged;
  const lock = list.isLocked ? LOCKED_WORDS : undefined;
  const editing = form?.kind === "edit" ? form.name : undefined;
  const taken = new Set(Object.keys(draft).filter((name) => name !== editing));

  const submitEntry = (name: string, argv: string[]) => {
    list.setDraft(withEntry(draft, name, argv, editing));
    setForm(null);
  };

  return (
    <div className={styles.block}>
      <p className={`${styles.stateLine} ${TONE_CLASS[line.tone]}`}>
        <Mark shape={line.shape} />
        {line.words}
      </p>
      {explainWords(view.state) && <p className={styles.quiet}>{explainWords(view.state)}</p>}
      <span className={styles.buttons}>
        {isApprovable && (
          <Button
            primary
            pending={list.isWaiting}
            quietReason={lock}
            onClick={() => void list.submit(view.commands)}
          >
            {approveWords}
          </Button>
        )}
        {form === null && view.state !== "unknown" && (
          <Button quietReason={lock} onClick={() => setForm({ kind: "add" })}>
            Add a command
          </Button>
        )}
        <span role="status" className={styles.status}>
          {list.isWaiting ? WAITING_WORDS : list.result}
        </span>
      </span>
      <ul className={styles.rows}>
        {rowsOf(draft).map((entry) => (
          <CommandRow
            key={entry.name}
            entry={entry}
            usedBy={view.usedBy[entry.name] ?? 0}
            error={list.rowErrors[entry.name]}
            isLocked={list.isLocked}
            onEdit={() => setForm({ kind: "edit", name: entry.name })}
            onRemove={() => list.setDraft(withoutEntry(draft, entry.name))}
          />
        ))}
      </ul>
      {form !== null && (
        <CommandForm
          key={editing ?? "add"}
          entry={rowsOf(draft).find((row) => row.name === editing)}
          toolClis={view.toolClis}
          takenNames={taken}
          onSubmit={submitEntry}
          onCancel={() => setForm(null)}
          lockReason={lock}
        />
      )}
      {list.isChanged && (
        <>
          <span className={styles.buttons}>
            <Button
              primary
              pending={list.isWaiting}
              quietReason={lock}
              onClick={() => void list.submit(draft)}
            >
              Save list
            </Button>
            <Button quietReason={lock} onClick={list.discard}>
              Discard
            </Button>
          </span>
          <p className={styles.quiet}>{SAVE_NOTE}</p>
        </>
      )}
    </div>
  );
}
