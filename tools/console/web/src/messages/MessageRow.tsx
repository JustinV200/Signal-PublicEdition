// One row of the chat stream in the Quiet Desk frame (MessageFrame: who and
// the time above the body; your messages a right-hand bubble). `claude`
// renders markdown, `action` is muted plain text followed by where the
// button's run has got to (sending, working, done with what it did), `note`
// (a console notice) is bold under a Note head so it cannot be missed. A reply
// cut off mid-stream ends with `(interrupted)`. Only a chat row fades while
// sending; back-to-back action rows sit closer than other messages. A failed
// delivery adds a `failed: …` line with a Retry button.
import { Markdown } from "../markdown";
import { progressWords, retryOrigin } from "../state";
import type { ActionProgress, LocalMessage, Origin } from "../state";
import { Button } from "../ui";
import styles from "./messages.module.css";
import { MessageFrame } from "./MessageFrame";

interface MessageRowProps {
  message: LocalMessage;
  /** The shown agent's name, for its replies. */
  agentName: string;
  /** True when the row appeared after the view mounted (animates in). */
  live: boolean;
  /** For action rows: how far the request has got. */
  progress?: ActionProgress;
  onRetry: (origin: Origin) => void;
}

function Body({ message, progress }: { message: LocalMessage; progress?: ActionProgress }) {
  if (message.kind === "action")
    return (
      <div className={`${styles.plain} ${styles.muted}`}>
        {message.text}
        {progress && progressWords(progress) && (
          <span className={styles.progress}>
            {" "}
            · {progressWords(progress)}
            {progress === "done" && message.result && `: ${message.result}`}
          </span>
        )}
      </div>
    );
  if (message.kind === "note")
    return <div className={`${styles.plain} ${styles.noteBody}`}>{message.text}</div>;
  if (message.role === "claude")
    return (
      <>
        <Markdown text={message.text} />
        {message.interrupted && <p className={styles.interrupted}>(interrupted)</p>}
      </>
    );
  return <div className={styles.plain}>{message.text}</div>;
}

/** A chat, action, note or reply row. */
export function MessageRow({ message, agentName, live, progress, onRetry }: MessageRowProps) {
  const origin = retryOrigin(message);
  const isAction = message.kind === "action";
  // An action row's `sending…` already says it, so only chat rows fade.
  const isFaded = message.delivery === "sending" && !isAction;
  const bodyClasses = [styles.body, isFaded && styles.sending].filter(Boolean);
  return (
    <MessageFrame
      message={message}
      agentName={agentName}
      live={live}
      className={isAction ? styles.action : undefined}
    >
      <div className={bodyClasses.join(" ")}>
        <Body message={message} progress={progress} />
        {message.delivery === "failed" && (
          <div className={styles.failed}>
            <span>failed: {message.error ?? "not delivered"}</span>
            {origin && <Button onClick={() => onRetry(origin)}>Retry</Button>}
          </div>
        )}
      </div>
    </MessageFrame>
  );
}
