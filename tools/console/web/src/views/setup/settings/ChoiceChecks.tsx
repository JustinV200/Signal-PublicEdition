// The control for a list setting with fixed `choices` (e.g. the browser's always-confirm
// actions): one checkbox per choice in schema order, plus a checked box for each saved item
// the choices lack (`<item> (not available)`) so saving never drops it unseen. The draft text
// is the checked items joined by `, `, or `none` when nothing is checked (setup's empty-list word).
import styles from "../setup.module.css";

const EMPTY_LIST_WORD = "none";
const LIST_SEPARATOR = ", ";

interface ChoiceChecksProps {
  /** The field's visible label text, repeated as the group's accessible name. */
  legend: string;
  choices: readonly string[];
  /** The draft text: items separated by commas, or `none`. */
  draft: string;
  onChange: (text: string) => void;
}

/** The saved or drafted items: split on commas, `none` and blanks dropped. */
function itemsOf(draft: string): string[] {
  return draft
    .split(",")
    .map((item) => item.trim())
    .filter((item) => item !== "" && item !== EMPTY_LIST_WORD);
}

/** The checkbox group for one list setting. */
export function ChoiceChecks({ legend, choices, draft, onChange }: ChoiceChecksProps) {
  const checked = new Set(itemsOf(draft));
  const offList = itemsOf(draft).filter((item) => !choices.includes(item));
  const rows = [
    ...choices.map((item) => ({ item, label: item })),
    ...offList.map((item) => ({ item, label: `${item} (not available)` })),
  ];
  const toggle = (item: string, isOn: boolean) => {
    const next = new Set(checked);
    if (isOn) next.add(item);
    else next.delete(item);
    // Schema order first, then the off-list items, so the text doesn't reshuffle as boxes flip.
    const ordered = rows.map((row) => row.item).filter((name) => next.has(name));
    onChange(ordered.length > 0 ? ordered.join(LIST_SEPARATOR) : EMPTY_LIST_WORD);
  };
  return (
    <fieldset className={styles.checkGroup}>
      <legend className="sr-only">{legend}</legend>
      {rows.map(({ item, label }) => (
        <label key={item} className={styles.check}>
          <input
            type="checkbox"
            checked={checked.has(item)}
            onChange={(event) => toggle(item, event.target.checked)}
          />
          {label}
        </label>
      ))}
    </fieldset>
  );
}
