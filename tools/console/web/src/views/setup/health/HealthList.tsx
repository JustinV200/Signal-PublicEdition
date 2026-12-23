// A health list: one row per check, each a mark, a name and words (the state's
// label, then what the check found), and the row's button on the right. A row
// with a fix shows it underneath in words, with the exact command and Copy
// (HealthFix). Settings' CONSOLE and TOOLS groups and the wizard's summary all
// render through it; the caller adds the buttons, if any (ToolHealthList adds
// a tool's). A caller can also put things after the name (renderAfterName).
import type { ReactNode } from "react";
import { Mark } from "../../../ui";
import styles from "./health.module.css";
import { HealthFix } from "./HealthFix";
import type { HealthItem } from "./healthWords";

interface HealthListProps {
  items: readonly HealthItem[];
  /** What goes after the name, in the name cell (Settings' hidden-tab chip and Open page); none when left out. */
  renderAfterName?: (item: HealthItem) => ReactNode;
  /** The row's controls (a tool's Set up, Fix or Add to Claude Code); none when left out. */
  renderAction?: (item: HealthItem) => ReactNode;
  /** What goes under the row, in the words' column (Settings' switch note); none when left out. */
  renderBelow?: (item: HealthItem) => ReactNode;
}

/** One row per item. */
export function HealthList({ items, renderAfterName, renderAction, renderBelow }: HealthListProps) {
  return (
    <ul className={styles.list}>
      {items.map((item) => (
        <li key={item.key} className={styles.row}>
          <span className={`${styles.mark} ${styles[`tone_${item.tone}`]}`} aria-hidden="true">
            <Mark shape={item.look.mark} />
          </span>
          <span className={styles.name}>
            {item.name}
            {renderAfterName?.(item)}
          </span>
          <span className={styles.words}>
            <strong>{item.look.label}</strong>
            {item.words && ` · ${item.words}`}
            {item.note && <span className={styles.note}> [{item.note}]</span>}
          </span>
          <span className={styles.controls}>{renderAction?.(item)}</span>
          {(item.fix || item.command) && (
            <HealthFix fix={item.fix} command={item.command} className={styles.fix} />
          )}
          {renderBelow && <div className={styles.below}>{renderBelow(item)}</div>}
        </li>
      ))}
    </ul>
  );
}
