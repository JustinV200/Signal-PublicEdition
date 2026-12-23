// A short table of named things with one figure and a time each (the keyforge adapters and CSVs,
// later the browser's downloads): the name in 600 as text, the figure in tabular numbers, the
// time. Under 720px the time moves to its own line. Names come from files: always text.
import { useShowMore } from "./ShowMore";
import styles from "../desk.module.css";

/** One row. */
export interface FileRow {
  /** Unique within the table. */
  key: string;
  name: string;
  /** `705 MB` or `2,310 rows`; "" for none. */
  figure: string;
  /** `14:02` or a date; "" for none. */
  when: string;
}

/** The table, `first` rows at first and then `Show 20 more`. */
export function FileTable({ rows, first }: { rows: readonly FileRow[]; first: number }) {
  const { shown, button } = useShowMore(rows.length, first);
  return (
    <>
      <ul className={styles.fileRows}>
        {rows.slice(0, shown).map((row) => (
          <li key={row.key} className={styles.fileRow}>
            <span className={styles.fileName}>{row.name}</span>
            <span className={styles.figure}>{row.figure}</span>
            <span className={styles.fileWhen}>{row.when}</span>
          </li>
        ))}
      </ul>
      {button}
    </>
  );
}
