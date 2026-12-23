// The list and the open place. One tree at both widths, so crossing 860px keeps what's typed
// and focused in the pane: stacked only drops the list behind a pane and adds `‹ Rooms`.
import type { ReactNode, RefObject } from "react";
import { Button } from "../../../ui";
import { closePlace } from "./nav";
import styles from "./rooms.module.css";

interface PanesProps {
  list: ReactNode;
  /** Null when nothing is open. */
  pane: ReactNode;
  /** Beside the list when nothing is open. */
  empty: ReactNode;
  isStacked: boolean;
  paneRef: RefObject<HTMLDivElement | null>;
  onListClick(): void;
}

export function Panes({ list, pane, empty, isStacked, paneRef, onListClick }: PanesProps) {
  return (
    <div className={styles.grid}>
      {(!isStacked || !pane) && (
        <div key="list" className={styles.list} onClickCapture={onListClick}>
          {list}
        </div>
      )}
      {pane ? (
        <div key="pane" className={styles.slot}>
          {isStacked && (
            <div>
              <Button onClick={closePlace}>‹ Rooms</Button>
            </div>
          )}
          <div ref={paneRef} className={styles.pane} tabIndex={-1}>
            {pane}
          </div>
        </div>
      ) : (
        !isStacked && <div key="empty">{empty}</div>
      )}
    </div>
  );
}
