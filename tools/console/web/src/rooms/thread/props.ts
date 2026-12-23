// What ThreadLog is given, apart from it so LogBox can name it without importing its parent.
import type { ReactNode } from "react";
import type { ThreadName } from "../../api/rooms";
import type { ThreadHandle } from "./data/useThread";

export interface ThreadLogProps {
  handle: ThreadHandle;
  room: string;
  thread: ThreadName;
  /** Your key. */
  you: string;
  /** Null when not known. */
  memberKeys: readonly string[] | null;
  /** Your names for @mentions; [] when not known. */
  yourLabels: readonly string[];
  unread: number | null;
  now: number;
  /** Shown instead of the rows when there are none. */
  empty: ReactNode;
  /** After the last row, inside the log: working lines, warnings. */
  tail?: ReactNode;
}
