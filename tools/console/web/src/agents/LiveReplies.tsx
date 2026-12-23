// The replies the shown agent is still writing (spec 7.16): each part's text
// grows as the deltas arrive, rendered as markdown, marked `writing…` with a
// pulsing dot. When the finished message arrives it replaces the part (the
// store drops the stream and the chat shows the message row), so nothing
// shows twice.
import { Markdown } from "../markdown";
import { agentLabel, streamsFor, targetAgent, useStore } from "../state";
import styles from "./agents.module.css";

/** One part mid-reply. Exported for the tests. */
export function LiveReply({ who, text }: { who: string; text: string }) {
  return (
    <article className={styles.live} aria-live="polite" aria-busy="true">
      <header className={styles.liveHead}>
        <span className={styles.agentName}>{who}</span>
        <span className={styles.writing}>
          writing…
          {/* The shared pulse (styles/motion.css), still under reduced motion. */}
          <span className={`${styles.caret} anim-pulse`} aria-hidden="true" />
        </span>
      </header>
      <Markdown text={text} />
    </article>
  );
}

/** The shown agent's parts mid-reply, oldest first. */
export function LiveReplies() {
  const { state } = useStore();
  const { agents } = state;
  const who = agentLabel(targetAgent(agents));
  return streamsFor(agents, agents.target).map((stream) => (
    <LiveReply key={stream.key} who={who} text={stream.text} />
  ));
}
