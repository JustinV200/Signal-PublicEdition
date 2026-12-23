// The list of boards (ds6 spec 2): a listbox with a roving tabindex, bordered in --rule. Up and
// Down move the cursor in the store (`boardCursorMove`) and focus follows.
// Rows: the to-do list, the idle board, then the saves in the daemon's order. With the daemon up
// and no saves, the empty state sits under the two fixed rows.
import { useEffect, useRef } from "react";
import type { KeyboardEvent, ReactNode } from "react";
import { boardRowKey, FIXED_ROWS, isRowShowing, useStore } from "../../../state";
import type { BoardRowInfo } from "../../../state";
import { formatRelative } from "../../../time";
import { BoardRow } from "./BoardRow";
import styles from "./whiteboard.module.css";

interface BoardListProps {
  rows: readonly BoardRowInfo[];
  selectedIndex: number;
  view: string | null;
  now: number;
  /** The daemon is up, so an empty list is `No saved boards` rather than unknown. */
  isOnline: boolean;
  /** The frame's empty state, drawn under the two fixed rows. */
  empty: ReactNode;
}

/** The list. */
export function BoardList({ rows, selectedIndex, view, now, isOnline, empty }: BoardListProps) {
  const { dispatch } = useStore();
  const listRef = useRef<HTMLDivElement>(null);

  // Roving focus: when the cursor moves while a row has focus, focus follows it.
  useEffect(() => {
    const list = listRef.current;
    if (!list || !list.contains(document.activeElement)) return;
    list.querySelector<HTMLElement>('[aria-selected="true"]')?.focus();
  }, [selectedIndex]);

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "ArrowDown") dispatch({ type: "boardCursorMove", delta: 1 });
    else if (event.key === "ArrowUp") dispatch({ type: "boardCursorMove", delta: -1 });
    else return;
    event.preventDefault();
  };

  return (
    <div
      ref={listRef}
      role="listbox"
      aria-label="boards"
      className={styles.list}
      onKeyDown={onKeyDown}
    >
      {rows.map((row, index) => (
        <BoardRow
          key={boardRowKey(row)}
          name={row.name}
          meta={row.updatedAt === null ? "" : `saved ${formatRelative(row.updatedAt, now)}`}
          selected={index === selectedIndex}
          showing={isRowShowing(row, view)}
          onSelect={() => dispatch({ type: "boardSelect", key: boardRowKey(row) })}
        />
      ))}
      {rows.length === FIXED_ROWS && isOnline && <div className={styles.empty}>{empty}</div>}
    </div>
  );
}
