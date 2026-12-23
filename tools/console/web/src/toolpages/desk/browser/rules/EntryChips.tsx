// A list of short entries as removable code chips with an add box: the allowed and blocked sites
// and the trusted chat sites. The add box says what is wrong with its text as you type (a word
// and a cross mark) and Enter adds. Entries are text nodes; nothing here saves (the editor's
// Save does).
import { useState } from "react";
import { Button, Mark } from "../../../../ui";
import styles from "./rules.module.css";

interface EntryChipsProps {
  /** Unique within the page: the add box's id (its label and hints hang off it). */
  id: string;
  label: string;
  addLabel: string;
  placeholder: string;
  note?: string;
  entries: readonly string[];
  /** Words for text that can't be added (given the entries already there), or null. */
  problemOf: (text: string, existing: readonly string[]) => string | null;
  /** The form an accepted text is stored in. */
  canonical: (text: string) => string;
  /** Why the chips and box are off (reading, or a save is waiting); undefined when on. */
  lockReason?: string;
  /** The tool's refusal of this list after a save. */
  error?: string;
  onAdd: (entry: string) => void;
  onRemove: (entry: string) => void;
}

/** The chips and the add box. */
export function EntryChips(props: EntryChipsProps) {
  const { id, label, addLabel, placeholder, note, entries, lockReason, error } = props;
  const [text, setText] = useState("");
  const problem = text.trim() === "" ? null : props.problemOf(text, entries);
  const isAddable = text.trim() !== "" && problem === null && !lockReason;
  const describedBy = [note && `${id}-note`, problem && `${id}-problem`].filter(Boolean).join(" ");
  const add = () => {
    if (!isAddable) return;
    props.onAdd(props.canonical(text));
    setText("");
  };
  return (
    <div className={styles.group}>
      <h4 className={styles.groupHead}>
        {label} <span className={styles.quiet}>· {entries.length}</span>
      </h4>
      {note && (
        <p id={`${id}-note`} className={styles.quiet}>
          {note}
        </p>
      )}
      {entries.length === 0 && <p className={styles.quiet}>none</p>}
      <ul className={styles.chipList}>
        {entries.map((entry) => (
          <li key={entry} className={styles.chip}>
            <code>{entry}</code>
            <button
              type="button"
              className={styles.chipRemove}
              aria-label={`Remove ${entry}`}
              title={lockReason ?? `Remove ${entry}`}
              disabled={Boolean(lockReason)}
              onClick={() => props.onRemove(entry)}
            >
              <span aria-hidden="true">✕</span>
            </button>
          </li>
        ))}
      </ul>
      <div className={styles.addRow}>
        <label htmlFor={id} className={styles.addLabel}>
          {addLabel}
        </label>
        <input
          id={id}
          className={styles.input}
          value={text}
          placeholder={placeholder}
          disabled={Boolean(lockReason)}
          aria-invalid={problem ? true : undefined}
          aria-describedby={describedBy || undefined}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            add();
          }}
        />
        <Button
          quietReason={isAddable ? undefined : (lockReason ?? "Type a site first")}
          onClick={add}
        >
          Add
        </Button>
      </div>
      {problem && (
        <p id={`${id}-problem`} className={styles.problem}>
          <Mark shape="cross" /> {problem}
        </p>
      )}
      {error && (
        <p className={styles.problem}>
          <Mark shape="cross" /> {error}
        </p>
      )}
    </div>
  );
}
