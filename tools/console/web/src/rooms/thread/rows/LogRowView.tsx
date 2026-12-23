// One row of the log, drawn by its kind. Other people's words are `rooms/said`'s to draw.
import type { ReactNode } from "react";
import type { RoomMessage } from "../../../api/rooms";
import { NoteLine, SaidRun } from "../../said";
import type { SaidRunProps } from "../../said";
import styles from "../thread.module.css";
import { DividerLine } from "./DividerLine";
import type { LogRow } from "./logRows";
import { SeenLine } from "./SeenLine";

/** What every run needs beside its own messages. */
export type RunContext = Pick<SaidRunProps, "you" | "yourLabels" | "now" | "budget">;

/** Entries of a kind this version can't show: a line without the kind, a name or a time. */
function UnknownLine({ messages }: { messages: readonly RoomMessage[] }) {
  const count = messages.length;
  const words =
    count === 1
      ? "? An entry this version can't show. Update Signal to see it."
      : `? ${count} entries this version can't show. Update Signal to see them.`;
  // One box inside another, so each message has a `data-hash` for scrolling to find.
  const marked = messages.reduceRight<ReactNode>(
    (inner, message) => <div data-hash={message.hash}>{inner}</div>,
    <p className={styles.unknown}>{words}</p>,
  );
  return <>{marked}</>;
}

export function LogRowView({ row, context }: { row: LogRow; context: RunContext }) {
  switch (row.kind) {
    case "run":
      return <SaidRun messages={row.messages} about={row.about} isLate={row.isLate} {...context} />;
    case "note":
      return <NoteLine message={row.message} now={context.now} />;
    case "unknown":
      return <UnknownLine messages={row.messages} />;
    case "divider":
      return <DividerLine words={row.words} />;
    case "seen":
      return <SeenLine readers={row.readers} isEveryone={row.isEveryone} />;
  }
}
