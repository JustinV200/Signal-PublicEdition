// A list of label / value / detail rows for the hardware pages (the Sleep mode SCREENS and RGB
// LIGHTS lists), in the Advanced facts' grid: the label (with an optional tag after it) on the
// left, the value and its bracketed detail on the right; the lines stack on the phone. A `!` row
// reads in 600 --warn. Everything shown came from a tool, so it is text nodes only.
import styles from "./hardware.module.css";

/** One row. */
export interface FactRowData {
  label: string;
  value: string;
  /** Small `--fg-3` word after the label (`projector`). */
  tag?: string;
  /** Shown in brackets after the value, in `--fg-2`. */
  detail?: string;
  /** A tooltip for the value. */
  title?: string;
  isWarn?: boolean;
}

/** The rows as a `<dl>`. */
export function FactRows({ rows }: { rows: readonly FactRowData[] }) {
  return (
    <dl className={`${styles.facts} ${styles.rowList}`}>
      {rows.map((row, index) => (
        <div key={index} className={styles.factRow}>
          <dt>
            {row.label}
            {row.tag && <span className={styles.tag}>{row.tag}</span>}
          </dt>
          <dd className={row.isWarn ? styles.warn : undefined}>
            <span title={row.title}>{row.value}</span>
            {row.detail && <span className={styles.caption}>[{row.detail}]</span>}
          </dd>
        </div>
      ))}
    </dl>
  );
}
