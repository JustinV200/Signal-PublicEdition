// The rows (ds7 2.2) as sections (Your schedules, Agent waits, Tool schedules) with each tool's
// schedules folded into one group; paging (thirty, then `Show N more`) is per section. A source
// that couldn't be read is one error line where its rows would be (`✗ Trading desk couldn't be
// read: ...`); filters that leave nothing read `No rows match these filters.` with `Show all`,
// in words, never an empty list.
import { useMemo } from "react";
import { Button } from "../../../../ui";
import type { NameOf } from "../data/actionWords";
import { groupRows } from "../data/groups";
import type { ListRow, ScheduleRow as ScheduleRowData } from "../data/types";
import styles from "./list.module.css";
import { RowSectionView } from "./groups";
import { useOpenGroups } from "./hooks/useOpenGroups";
import type { Nav } from "./hooks/useNav";
import type { RowActions } from "./hooks/useRowActions";

interface RowListProps {
  rows: ListRow[];
  /** Whether any row exists before the filters (so `No rows match` and not the empty block). */
  hasRows: boolean;
  now: Date;
  nameOf: NameOf;
  actions: RowActions;
  nav: Nav;
  onEdit: (row: ScheduleRowData) => void;
  /** The key of the row a save just made, shown first and raised; null for none. */
  pinnedKey: string | null;
  writesOff: string | undefined;
  platform: "windows" | "linux";
  onShowAll: () => void;
}

/** The list, or the no-match words. */
export function RowList({ rows, hasRows, pinnedKey, onShowAll, ...rest }: RowListProps) {
  const openGroups = useOpenGroups();
  const sections = useMemo(() => groupRows(rows), [rows]);
  if (rows.length === 0 && hasRows) {
    return (
      <p className={styles.notice}>
        No rows match these filters. <Button onClick={onShowAll}>Show all</Button>
      </p>
    );
  }
  return (
    <>
      {sections.map((section) => (
        <RowSectionView
          key={section.id}
          section={section}
          pinnedKey={pinnedKey}
          openGroups={openGroups}
          {...rest}
        />
      ))}
    </>
  );
}
