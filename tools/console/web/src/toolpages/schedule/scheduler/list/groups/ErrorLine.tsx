// A source of schedules that couldn't be read: one line where its rows would be, with Copy
// context for an agent that is to find out why.
import { CopyContextButton, useCopyContext } from "../../../../../context";
import { Mark } from "../../../../../ui";
import { SOURCE_SHAPE } from "../../data/rowWords";
import type { ErrorRow } from "../../data/types";
import styles from "../list.module.css";
import { sourceErrorContext } from "../scheduleContext";
import { SourceTag } from "../SourceTag";

/** The line for `row`. */
export function ErrorLine({ row }: { row: ErrorRow }) {
  const info = () => sourceErrorContext(row);
  const context = useCopyContext(info);
  return (
    <li className={styles.item} onContextMenu={context.onContextMenu}>
      {context.menu}
      <div className={styles.row}>
        <SourceTag shape={SOURCE_SHAPE[row.source]} word={row.sourceLabel} />
        <span className={styles.errorRow}>
          <Mark shape="cross" />
          {row.error}
        </span>
        <span className={styles.note}>
          <CopyContextButton info={info} />
        </span>
      </div>
    </li>
  );
}
