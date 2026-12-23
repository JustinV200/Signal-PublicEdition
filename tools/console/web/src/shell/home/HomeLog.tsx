// The log in Home's sheet (ds1 4.3): only the shown agent's rows, with day
// dividers, the thinking radar from a send until the reply starts, the reply
// still streaming and the `↓ N new` pill. It scrolls
// inside the sheet and follows its end while you are there; at the bottom it
// marks every row seen (Home's `2 new` clears). Rows that arrive after mount
// animate in; replayed history doesn't.
import { Fragment, useRef, useState } from "react";
import { LiveReplies, ThinkingLine } from "../../agents";
import { EmptyState } from "../../empty";
import { NewPill, useFollow } from "../../scroll";
import {
  actionProgress,
  agentLabel,
  chatTailKey,
  isLiveEnd,
  isRowFor,
  targetAgent,
  useStore,
} from "../../state";
import { isSameDay, toMs } from "../../time";
import { DateDivider, MessageRow } from "../../messages";
import styles from "./home.module.css";
import { useRevealOnSend } from "./useRevealOnSend";

/** The shown agent's conversation log. */
export function HomeLog() {
  const { state, dispatch, sender } = useStore();
  const { agents } = state;
  const logRef = useRef<HTMLDivElement>(null);
  const mainId = agents.tree?.main?.id ?? null;
  const messages = state.messages.filter((row) => isRowFor(row, mainId, agents.target));
  const agentName = agentLabel(targetAgent(agents));
  const [mountedAt] = useState(() => Date.now());
  const follow = useFollow(logRef, messages.length, {
    onAtBottom: () => dispatch({ type: "chatSeen" }),
    isLiveEnd: isLiveEnd(messages, mountedAt),
    tailKey: chatTailKey(agents),
  });

  // The log is its own scroller inside Home's body: a send scrolls both to their end.
  useRevealOnSend(logRef, state.messages);

  return (
    <div ref={logRef} className={styles.log}>
      {messages.length === 0 && (
        <EmptyState label="No messages yet">Type below; {agentName} answers here.</EmptyState>
      )}
      {messages.map((message, index) => (
        // A local send keeps its temp id as the key, so taking the server id does not remount the row.
        <Fragment key={message.localId ?? message.id}>
          {(index === 0 || !isSameDay(messages[index - 1].at, message.at)) && (
            <DateDivider at={message.at} />
          )}
          <MessageRow
            message={message}
            agentName={agentName}
            live={toMs(message.at) >= mountedAt}
            progress={message.kind === "action" ? actionProgress(message) : undefined}
            onRetry={sender.retry}
          />
        </Fragment>
      ))}
      <LiveReplies />
      <ThinkingLine last={messages.at(-1)} agentId={agents.target} />
      <NewPill count={follow.newCount} onClick={follow.jumpToBottom} />
    </div>
  );
}
