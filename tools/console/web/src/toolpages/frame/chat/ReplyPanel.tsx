// Main's reply panel (ds3 frame spec 3.8): opens above the chat box inside the
// sticky strip, so the question and answer are read where they were typed. It
// shows the thinking radar (`Thinking…`, or `Queued: Main is busy`) until Main's
// text starts, shows Main's live text as it is written, then each finished reply as markdown.
// The reply is also in Home's chat. Only Main's text goes through Markdown.
import type { LocalMessage } from "../../../state";
import { agentLabel, streamsFor, useStore } from "../../../state";
import { ThinkingLine } from "../../../agents";
import { Markdown } from "../../../markdown";
import { formatClock } from "../../../time";
import { Button } from "../../../ui";
import { MessageFrame } from "../../../messages";
import styles from "./chat.module.css";
import { streamsFrom } from "./replyRows";

interface ReplyPanelProps {
  /** The tool's short name, for `about <name>`. */
  name: string;
  /** The page's own message, or a stand-in still sending until its echo lands. */
  question: LocalMessage;
  /** Main's finished replies after the page's message. */
  replies: readonly LocalMessage[];
  /** Epoch ms the question was sent, for the head's time before a reply. */
  sentAt: number;
  onClose: () => void;
  onOpenHome: () => void;
}

/** The panel. */
export function ReplyPanel({
  name,
  question,
  replies,
  sentAt,
  onClose,
  onOpenHome,
}: ReplyPanelProps) {
  const { state } = useStore();
  const main = state.agents.tree?.main ?? null;
  // Only Main's text that started after this question (or its last reply) is shown under it.
  const since = streamsFrom(replies, sentAt);
  const streams = streamsFor(state.agents, main?.id ?? null).filter(
    (stream) => stream.startedAt >= since,
  );
  const who = agentLabel(main);
  return (
    <section className={`${styles.reply} anim-rise`} role="region" aria-label="Main's reply">
      <header className={styles.replyHead}>
        <span>
          <span className={styles.replyWho}>Main</span>
          <span className={styles.replyMeta}>
            {" "}
            · {formatClock(replies[0]?.at ?? sentAt)} · about {name} · also in Home
          </span>
        </span>
        <span className={styles.replyButtons}>
          <Button onClick={onOpenHome}>Open in Home</Button>
          <Button onClick={onClose}>Close</Button>
        </span>
      </header>
      <ThinkingLine last={replies.at(-1) ?? question} agentId={main?.id ?? null} />
      {replies.map((reply) => (
        <MessageFrame
          key={reply.id}
          message={reply}
          agentName={who}
          live={false}
          className={styles.replyRow}
        >
          <Markdown text={reply.text} />
        </MessageFrame>
      ))}
      {streams.map((stream) => (
        <Markdown key={stream.key} text={stream.text} />
      ))}
    </section>
  );
}
