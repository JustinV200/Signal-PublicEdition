// An editable list of short texts as chips (places, roles, job sites, scan words): each chip has
// a remove x (off at `minChips`: a run needs a place and a role), and an add field with an Add
// button. A bad text says what is wrong in words and a cross mark. Chips are text nodes.
import { useState } from "react";
import { Button, Mark } from "../../../../ui";
import { chipProblem } from "./draft";
import type { Limits } from "./parseRunSettings";
import styles from "./settings.module.css";

interface ChipListProps {
  /** Unique on the page: the add field's id. */
  id: string;
  label: string;
  chips: readonly string[];
  limits: Limits;
  onChange: (chips: string[]) => void;
  /** The fewest chips the x leaves; 0 for a list that may be empty. */
  minChips?: number;
  /** The add field's words; "Add to <label>" without them. */
  addLabel?: string;
}

/** The label, chips and add field. */
export function ChipList(props: ChipListProps) {
  const { id, label, chips, limits, onChange, minChips = 1 } = props;
  const addLabel = props.addLabel ?? `Add to ${label.toLowerCase()}`;
  const [text, setText] = useState("");
  const clean = text.trim();
  const problem = clean === "" ? null : chipProblem(clean, chips, limits);
  const isFull = chips.length >= limits.maxChips;
  const why = isFull
    ? `up to ${limits.maxChips} items`
    : clean === ""
      ? "Type one first"
      : undefined;
  const isAddable = clean !== "" && !problem && !isFull;
  const add = () => {
    if (!isAddable) return;
    onChange([...chips, clean]);
    setText("");
  };
  return (
    <div className={styles.group}>
      <h4 className={styles.groupHead}>
        {label} <span className={styles.quiet}>· {chips.length}</span>
      </h4>
      <ul className={styles.chipList}>
        {chips.map((chip) => (
          <li key={chip} className={styles.chip}>
            <span>{chip}</span>
            <button
              type="button"
              className={styles.chipRemove}
              aria-label={`Remove ${chip}`}
              title={chips.length <= minChips ? "at least one is needed" : `Remove ${chip}`}
              disabled={chips.length <= minChips}
              onClick={() => onChange(chips.filter((c) => c !== chip))}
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
          maxLength={limits.chipChars + 1}
          aria-invalid={problem ? true : undefined}
          aria-describedby={problem ? `${id}-problem` : undefined}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            add();
          }}
        />
        <Button quietReason={isAddable ? undefined : why} onClick={add}>
          Add
        </Button>
      </div>
      {isFull && <p className={styles.quiet}>Up to {limits.maxChips} items.</p>}
      {problem && (
        <p id={`${id}-problem`} className={styles.problem}>
          <Mark shape="cross" /> {problem}
        </p>
      )}
    </div>
  );
}
