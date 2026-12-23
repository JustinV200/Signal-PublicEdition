// One board in the list (ds6 spec 2): `▸` and a --bg-3 fill when selected, the name in 600,
// `saved <relative>` quiet, and `Showing` in 600 while it is on the projector. A click or focus
// only selects; the preview's button does the sending. Names come from the daemon: text only.
import { Mark } from "../../../ui";
import styles from "./whiteboard.module.css";

interface BoardRowProps {
  name: string;
  meta: string;
  selected: boolean;
  showing: boolean;
  onSelect: () => void;
}

/** A selectable row (roving tabindex: only the selected row is tabbable). */
export function BoardRow({ name, meta, selected, showing, onSelect }: BoardRowProps) {
  return (
    <button
      type="button"
      role="option"
      aria-selected={selected}
      tabIndex={selected ? 0 : -1}
      className={`${styles.row} ${selected ? styles.selected : ""}`}
      onClick={onSelect}
      onFocus={onSelect}
    >
      <span className={styles.cursor} aria-hidden="true">
        {selected && <Mark shape="triangle" />}
      </span>
      <span className={styles.name}>{name}</span>
      <span className={styles.meta}>{meta}</span>
      <span className={styles.tag}>{showing ? "Showing" : ""}</span>
    </button>
  );
}
