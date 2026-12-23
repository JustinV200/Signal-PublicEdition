// One phone chat row in the desktop's Quiet Desk frame (messages'
// MessageFrame: who and the time above the body; your messages a right-hand
// bubble). Claude's reply is markdown in the theme's text face, a note in
// 600, an action row muted. Under the owner's own rows sits where the message
// has got to: `sending…`, `sent`, `done: …`, or a cross with `failed: <why>`
// and Retry.
import { Markdown } from "../../markdown";
import { actionProgress, progressWords, retryOrigin } from "../../state";
import type { LocalMessage, Origin } from "../../state";
import { Button, Mark } from "../../ui";
import { MessageFrame } from "../../messages";
import styles from "./chat.module.css";

interface ChatRowProps {
  message: LocalMessage;
  /** The shown agent's name, for its replies. */
  agentName: string;
  /** True when the row arrived after the tab opened (animates in). */
  live: boolean;
  onRetry: (origin: Origin) => void;
}

function Body({ message }: { message: LocalMessage }) {
  if (message.kind === "note") return <div className={styles.note}>{message.text}</div>;
  if (message.kind === "action") return <div className={styles.muted}>{message.text}</div>;
  if (message.role === "claude")
    return (
      <div className={styles.reply}>
        <Markdown text={message.text} />
        {message.interrupted && <p className={styles.interrupted}>(interrupted)</p>}
      </div>
    );
  return <div className={styles.plain}>{message.text}</div>;
}

/** `sending…`, `sent`, `done: <result>`, or the failure with Retry; nothing for rows with no delivery. */
function Delivery({ message, onRetry }: Pick<ChatRowProps, "message" | "onRetry">) {
  if (message.delivery === undefined) return null;
  const progress = actionProgress(message);
  if (progress === "failed") {
    const origin = retryOrigin(message);
    return (
      <div className={styles.failed}>
        <div className={styles.failedWords}>
          <Mark shape="cross" />
          <span>failed: {message.error ?? "not delivered"}</span>
        </div>
        {origin && <Button onClick={() => onRetry(origin)}>Retry</Button>}
      </div>
    );
  }
  const result = progress === "done" && message.result ? `: ${message.result}` : "";
  return <div className={styles.delivery}>{`${progressWords(progress)}${result}`}</div>;
}

/** A chat, action, note or reply row. */
export function ChatRow({ message, agentName, live, onRetry }: ChatRowProps) {
  return (
    <MessageFrame message={message} agentName={agentName} live={live}>
      <Body message={message} />
      <Delivery message={message} onRetry={onRetry} />
    </MessageFrame>
  );
}
