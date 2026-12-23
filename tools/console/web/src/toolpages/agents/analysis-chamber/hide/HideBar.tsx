// The bar above the chamber's rows: Hide all failed, Show hidden and the display-only note.
import { Button } from "../../../../ui";
import styles from "../chamber.module.css";

interface HideBarProps {
  failedCount: number;
  hiddenCount: number;
  isShowingHidden: boolean;
  onHideFailed: () => void;
  onToggleHidden: () => void;
  /** Id of the span around the toggle, so focus can return to it when a row disappears. */
  toggleId: string;
}

/** The hide bar; the note always shows. */
export function HideBar(props: HideBarProps) {
  const { failedCount, hiddenCount, isShowingHidden } = props;
  return (
    <div className={styles.hideBar}>
      {failedCount > 0 && (
        <Button
          onClick={props.onHideFailed}
          title="Hide every failed run from this list. Nothing is deleted."
        >
          Hide all failed ({failedCount})
        </Button>
      )}
      {hiddenCount > 0 && (
        <span id={props.toggleId}>
          <Button expanded={isShowingHidden} onClick={props.onToggleHidden}>
            {isShowingHidden
              ? `Stop showing hidden (${hiddenCount})`
              : `Show hidden (${hiddenCount})`}
          </Button>
        </span>
      )}
      <span className={styles.hideNote}>
        Hiding only tidies this list in this browser. Runs and their files are never deleted.
      </span>
    </div>
  );
}
