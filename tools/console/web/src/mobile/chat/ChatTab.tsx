// The phone page's Chat: the agent list (tap one to message it), the shown
// agent's head (Start / Restart / Clear), its log with day dividers, the
// thinking radar from a send until the reply starts, the reply still streaming
// and the `↓ N new` pill (the waiting Allow/Deny cards are pinned above the
// message box, in Composer, not in the log),
// following its end like Home's chat
// (scroll's useFollow). While it is scrolled to the bottom every row counts as
// seen, which clears the tab's `N new`. A change in the last row's delivery
// re-pins it too, so a failed send's Retry stays in view. The message box is the shell's
// Composer, below the scroller.
import { Fragment, useState } from "react";
import type { RefObject } from "react";
import { AgentHead, AgentTree, LiveReplies, ThinkingLine } from "../../agents";
import { EmptyState } from "../../empty";
import { NewPill, useFollow } from "../../scroll";
import { agentLabel, chatTailKey, isLiveEnd, isRowFor, targetAgent, useStore } from "../../state";
import type { LocalMessage } from "../../state";
import { isSameDay, toMs } from "../../time";
import { DateDivider } from "../../messages";
import { ChatRow } from "./ChatRow";
import styles from "./chat.module.css";

/**
 * The last row's delivery state (and error), so a send that fails at the end
 * re-pins the log and its Retry isn't left below the fold.
 */
function tailDelivery(messages: readonly LocalMessage[]): string {
  const last = messages.at(-1);
  return last ? `${last.delivery ?? ""}:${last.error ?? ""}` : "";
}

/** The chat log inside the shell's scrolling `<main>`. */
export function ChatTab({ scrollRef }: { scrollRef: RefObject<HTMLElement | null> }) {
  const { state, dispatch, sender } = useStore();
  const { agents } = state;
  // Only the shown agent's rows (main's by default).
  const mainId = agents.tree?.main?.id ?? null;
  const messages = state.messages.filter((row) => isRowFor(row, mainId, agents.target));
  const agentName = agentLabel(targetAgent(agents));
  const [mountedAt] = useState(() => Date.now());
  const follow = useFollow(scrollRef, messages.length, {
    onAtBottom: () => dispatch({ type: "chatSeen" }),
    isLiveEnd: isLiveEnd(messages, mountedAt),
    // A growing reply or a new approval re-pins the end too.
    tailKey: `${tailDelivery(messages)}|${chatTailKey(agents)}`,
  });

  return (
    <div className={`frame view ${styles.log}`}>
      <div className={styles.agents}>
        <AgentTree />
      </div>
      <AgentHead showModelReason />
      {messages.length === 0 && (
        <EmptyState label="No messages yet">
          Type below and tap Send. The agent you picked answers here.
        </EmptyState>
      )}
      {messages.map((message, index) => (
        // A local send keeps its temp id as the key, so taking the server id does not remount the row.
        <Fragment key={message.localId ?? message.id}>
          {(index === 0 || !isSameDay(messages[index - 1].at, message.at)) && (
            <DateDivider at={message.at} />
          )}
          <ChatRow
            message={message}
            agentName={agentName}
            live={toMs(message.at) >= mountedAt}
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
