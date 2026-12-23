// One line of Settings > Models that opens with a mark: the shape is the second cue beside the
// words, never colour alone. Text between backticks is shown as a command.
import type { ReactNode } from "react";
import { Mark } from "../../ui";
import type { MarkShape } from "../../ui";
import styles from "./settings.module.css";

interface LineProps {
  shape: MarkShape;
  children: ReactNode;
  role?: "status" | "alert";
  /** The boxed warning look. */
  isWarning?: boolean;
}

/** `<mark> <words>`, wrapping under the words. */
export function Line({ shape, children, role, isWarning = false }: LineProps) {
  const words =
    typeof children === "string"
      ? children.split("`").map((part, i) => (i % 2 ? <code key={i}>{part}</code> : part))
      : children;
  return (
    <p className={isWarning ? `${styles.line} ${styles.warn}` : styles.line} role={role}>
      <Mark shape={shape} />
      <span>{words}</span>
    </p>
  );
}
