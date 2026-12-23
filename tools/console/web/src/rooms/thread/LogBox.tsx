// The scrolling box of a thread that has been read: rows, scrolling and read marks. It is mounted
// at the first good read and stays until the panel closes, which is what the unread line and the
// thread's formatting budget are kept by.
import { useMemo, useRef, useState } from "react";
import type { RoomMessage } from "../../api/rooms";
import { NewPill } from "../../scroll";
import { newFormatBudget } from "../said";
import { EarlierBlock } from "./EarlierBlock";
import { useReadMarks } from "./read/useReadMarks";
import { LogRowView } from "./rows/LogRowView";
import { logRows } from "./rows/logRows";
import type { LogRow } from "./rows/logRows";
import { unreadDivider } from "./rows/unreadDivider";
import { useLogScroll } from "./scroll/useLogScroll";
import styles from "./thread.module.css";
import type { ThreadLogProps } from "./props";

const NAMES = { chat: "Chat", agent: "Agent thread" };

/** The messages a row draws. */
const drawn = (row: LogRow): readonly RoomMessage[] =>
  row.kind === "note" ? [row.message] : "messages" in row ? row.messages : [];

export function LogBox(props: ThreadLogProps & { messages: readonly RoomMessage[] }) {
  const { handle, room, thread, you, memberKeys, yourLabels, unread, now, messages } = props;
  const { seen, next, skipped } = handle.view;
  const log = useRef<HTMLDivElement>(null);
  const [budget] = useState(newFormatBudget);
  // Worked out once, here: reading marks the thread read, and the line must not move.
  const [divider] = useState(() => unreadDivider(messages, unread, next !== null));
  const rows = useMemo(
    () => logRows({ messages, seen }, { divider, memberKeys, you }),
    [messages, seen, divider, memberKeys, you],
  );
  // New whenever the rows are: a row split by a `Seen by` line draws new elements to watch.
  const marked = useMemo(() => rows.flatMap(drawn), [rows]);
  useReadMarks(log, { room, thread, messages: marked, unread });
  const { newCount, toEnd } = useLogScroll(log, {
    messages,
    startAt: divider?.before ?? null,
    unread,
  });
  // Not when lines were skipped or more lies behind: the thread isn't empty then.
  const isEmpty = messages.length === 0 && next === null && skipped === 0;
  const context = { you, yourLabels, now, budget };

  return (
    <div
      ref={log}
      className={styles.log}
      role="log"
      aria-live="off"
      aria-label={NAMES[thread]}
      tabIndex={0}
    >
      {/* The log's only child, so anything that changes size in it is seen. */}
      <div className={styles.content}>
        {next !== null && <EarlierBlock handle={handle} log={log} />}
        {isEmpty
          ? props.empty
          : rows.map((row) => <LogRowView key={row.key} row={row} context={context} />)}
        {props.tail}
        <NewPill count={newCount} onClick={toEnd} />
      </div>
    </div>
  );
}
