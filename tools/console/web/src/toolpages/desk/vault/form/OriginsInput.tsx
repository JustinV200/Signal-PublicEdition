// The sites a login may fill on, as removable code chips with an add box. Enter adds (and never
// submits the form). A typed address is cut to its https origin; why one is refused shows in
// words with a cross mark. Entries are text nodes. Nothing here saves.
import { useState } from "react";
import { Button, Mark } from "../../../../ui";
import { checkOrigin, MAX_ORIGINS } from "./formRules";
import styles from "./form.module.css";

interface OriginsInputProps {
  /** The add box's id (the label points at it). */
  id: string;
  origins: string[];
  onChange: (origins: string[]) => void;
  /** The form's own error for this field (e.g. no site yet), already in words. */
  error?: string;
  describedBy?: string;
}

/** The chips and the add box. */
export function OriginsInput({ id, origins, onChange, error, describedBy }: OriginsInputProps) {
  const [text, setText] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const add = () => {
    setNote(null);
    const check = checkOrigin(text);
    if ("error" in check) return setProblem(check.error);
    if (origins.includes(check.origin)) return setProblem("Already listed.");
    if (origins.length >= MAX_ORIGINS) return setProblem(`${MAX_ORIGINS} sites at most.`);
    setProblem(null);
    setNote(check.note);
    onChange([...origins, check.origin]);
    setText("");
  };
  const shown = problem ?? error ?? null;
  return (
    <div className={styles.origins}>
      <ul className={styles.chipList} aria-label="Sites">
        {origins.map((origin) => (
          <li key={origin} className={styles.chip}>
            <code>{origin}</code>
            <button
              type="button"
              className={styles.chipRemove}
              aria-label={`Remove ${origin}`}
              onClick={() => onChange(origins.filter((o) => o !== origin))}
            >
              Remove
            </button>
          </li>
        ))}
      </ul>
      <div className={styles.addRow}>
        <input
          id={id}
          className={styles.input}
          value={text}
          placeholder="https://example.com"
          aria-invalid={shown ? true : undefined}
          aria-describedby={
            [describedBy, shown && `${id}-problem`].filter(Boolean).join(" ") || undefined
          }
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            add();
          }}
        />
        <Button quietReason={text.trim() === "" ? "Type a site first" : undefined} onClick={add}>
          Add
        </Button>
      </div>
      {note && <p className={styles.quiet}>{note}</p>}
      {shown && (
        <p id={`${id}-problem`} className={styles.problem}>
          <Mark shape="cross" /> {shown}
        </p>
      )}
    </div>
  );
}
