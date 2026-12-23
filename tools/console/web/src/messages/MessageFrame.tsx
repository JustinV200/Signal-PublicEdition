// The Quiet Desk message frame shared by the desktop's MessageRow and the
// phone's ChatRow: a head line (who, in the display face, then the time) above
// the row's body. The owner's own messages sit right, in an --accent-soft
// bubble; everyone else's run full width on the sheet. Who is always a word
// (You, the agent's name, Note, Action), so side and fill are never the only cue.
import type { ReactNode } from "react";
import type { LocalMessage } from "../state";
import { formatClock } from "../time";
import styles from "./message.module.css";

interface MessageFrameProps {
  message: LocalMessage;
  /** The shown agent's name, for its replies (`agentLabel`). */
  agentName: string;
  /** True when the row appeared after the view mounted (animates in). */
  live: boolean;
  /** The row's own classes (its spacing, an action group). */
  className?: string;
  children: ReactNode;
}

/** Who a row is from, in words: `You`, the agent's name, `Note` or `Action`. */
export function messageWho(message: LocalMessage, agentName: string): string {
  if (message.kind === "note") return "Note";
  if (message.kind === "action") return "Action";
  return message.role === "you" ? "You" : agentName;
}

/** One message: `who  HH:MM`, then `children`; the owner's chat rows as a right-hand bubble. */
export function MessageFrame({ message, agentName, live, className, children }: MessageFrameProps) {
  const isMine = message.role === "you" && message.kind === "chat";
  const classes = [styles.msg, isMine && styles.mine, live && "anim-row", className];
  return (
    <article className={classes.filter(Boolean).join(" ")}>
      <header className={styles.head}>
        <span className={message.kind === "note" ? `${styles.who} ${styles.note}` : styles.who}>
          {messageWho(message, agentName)}
        </span>
        <time className={styles.time}>{formatClock(message.at)}</time>
      </header>
      {children}
    </article>
  );
}
