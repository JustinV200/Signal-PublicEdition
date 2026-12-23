// The one short mark line of a tree row or a task row; nothing for an unmarked agent. A span, so
// it may sit inside a row's button.
import type { RoomMark } from "../../api";
import { useTicker } from "../../time";
import styles from "./mark.module.css";
import { markLine } from "./markWords";

const CLOCK_MS = 60_000;

/** `className` places the line in its row's grid. */
export function MarkLine({ mark, className }: { mark: RoomMark; className?: string }) {
  const words = markLine(mark, useTicker(CLOCK_MS));
  if (words === null) return null;
  return <span className={[styles.line, className].filter(Boolean).join(" ")}>{words}</span>;
}
