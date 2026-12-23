// The chevron that opens a Skills row's one-sentence explanation. It sits inside the
// option on purpose: the listbox owns focus through aria-activedescendant (ds2 4.1), so
// the button is not a tab stop (tabIndex -1) and keyboard users use Right / Left on the
// selected row instead; MenuRow points the option's aria-describedby at the sentence
// while it is open so a screen reader reads it. Clicking never picks or moves focus.
import { Mark } from "../../../../ui";
import styles from "./popover.module.css";

interface SummaryToggleProps {
  name: string;
  open: boolean;
  /** The id of the explanation this button shows and hides. */
  summaryId: string;
  onToggle(): void;
}

/** The chevron button for one skill row. */
export function SummaryToggle({ name, open, summaryId, onToggle }: SummaryToggleProps) {
  return (
    <button
      type="button"
      tabIndex={-1}
      className={styles.chev}
      aria-expanded={open}
      aria-controls={summaryId}
      aria-label={`What ${name} does`}
      title={open ? "Hide explanation" : "Show explanation"}
      // Keeps focus in the list, as a row click does.
      onMouseDown={(event) => event.preventDefault()}
      onClick={(event) => {
        event.stopPropagation();
        onToggle();
      }}
    >
      <span className={styles.caret} aria-hidden="true">
        <Mark shape="triangle" />
      </span>
    </button>
  );
}
