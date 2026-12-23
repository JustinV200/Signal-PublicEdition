// The active owner notes, newest first: when it was sent, the text (a text node, line breaks
// kept), the attached file's name in <code>, and Remove with an in-place question. A failed
// remove is worded under the list by the panel.
import { useState } from "react";
import { Button, ConfirmInPlace } from "../../../../../ui";
import type { OwnerNote } from "../parseRunSettings";
import { noteWhen } from "../settingsWords";
import styles from "../settings.module.css";

const REMOVE_QUESTION = "Remove this note? Future runs won't see it.";

interface NoteListProps {
  notes: readonly OwnerNote[];
  /** Removes a note; words its own failure. */
  onRemove: (id: string) => Promise<void>;
}

/** The notes as a list; `No notes yet` when empty. */
export function NoteList({ notes, onRemove }: NoteListProps) {
  const [confirming, setConfirming] = useState<string | null>(null);
  if (notes.length === 0) return <p className={styles.quiet}>No notes yet.</p>;
  return (
    <ul className={styles.noteList}>
      {notes.map((note) => (
        <li key={note.id} className={styles.note}>
          <span className={styles.noteWhen}>{noteWhen(note.at)}</span>
          <span className={styles.noteText}>{note.text}</span>
          {note.file && (
            <span className={styles.noteFile}>
              file: <code>{note.file}</code>
            </span>
          )}
          <span className={styles.noteActs}>
            {confirming === note.id ? (
              <ConfirmInPlace
                question={REMOVE_QUESTION}
                onYes={async () => {
                  await onRemove(note.id);
                  setConfirming(null);
                }}
                onNo={() => setConfirming(null)}
              />
            ) : (
              <Button onClick={() => setConfirming(note.id)}>Remove</Button>
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}
