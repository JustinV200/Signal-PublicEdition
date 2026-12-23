// One Make one with Claude run in progress (ds2 5): `◐ Making`, the manager's name and its
// percent, with Open in Home and Stop. It comes from the agent tree, not from a route.
import { Button, Mark } from "../../../../ui";
import styles from "./list.module.css";
import type { MakingRow as MakingRowData } from "./listModel";

interface MakingRowProps {
  row: MakingRowData;
  /** True while this row's Stop request runs. */
  isStopping: boolean;
  onOpenHome: (id: string) => void;
  onStop: (id: string) => void;
}

/** A Making row. */
export function MakingRow({ row, isStopping, onOpenHome, onStop }: MakingRowProps) {
  return (
    <li className={styles.row}>
      <span className={styles.name}>{row.name}</span>
      <span className={styles.warnWord}>
        <Mark shape="half" /> Making
      </span>
      <span className={styles.side}>
        <Button onClick={() => onOpenHome(row.id)}>Open in Home</Button>
        <Button pending={isStopping} onClick={() => onStop(row.id)}>
          Stop
        </Button>
      </span>
      <span className={styles.note}>from Make one with Claude · {row.pct}%</span>
    </li>
  );
}
