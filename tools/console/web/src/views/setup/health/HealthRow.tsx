// One row of a health list: a mark, the name, words, the caller's controls, then its fix. Right-
// click copies its context for an agent; a row whose check failed also has a button for that.
import type { ReactNode } from "react";
import { CopyContextButton, useCopyContext } from "../../../context";
import { Mark } from "../../../ui";
import styles from "./health.module.css";
import { healthContext } from "./healthContext";
import { HealthFix } from "./HealthFix";
import type { HealthItem } from "./healthWords";

interface HealthRowProps {
  item: HealthItem;
  /** After the name, in its cell. */
  afterName?: ReactNode;
  controls?: ReactNode;
  /** Under the row, in the words' column; undefined for no such line. */
  below?: ReactNode;
}

/** The row for `item`. */
export function HealthRow({ item, afterName, controls, below }: HealthRowProps) {
  const info = () => healthContext(item);
  const context = useCopyContext(info);
  return (
    <li className={styles.row} onContextMenu={context.onContextMenu}>
      {context.menu}
      <span className={`${styles.mark} ${styles[`tone_${item.tone}`]}`} aria-hidden="true">
        <Mark shape={item.look.mark} />
      </span>
      <span className={styles.name}>
        {item.name}
        {afterName}
      </span>
      <span className={styles.words}>
        <strong>{item.look.label}</strong>
        {item.words && ` · ${item.words}`}
        {item.note && <span className={styles.note}> [{item.note}]</span>}
      </span>
      <span className={styles.controls}>{controls}</span>
      {(item.fix || item.command) && (
        <HealthFix fix={item.fix} command={item.command} className={styles.fix} />
      )}
      {item.tone === "bad" && (
        <div className={styles.fix}>
          <CopyContextButton info={info} />
        </div>
      )}
      {below !== undefined && <div className={styles.below}>{below}</div>}
    </li>
  );
}
