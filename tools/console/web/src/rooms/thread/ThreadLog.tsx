// A thread's log with everything around it: loading and failed reads, what couldn't be shown,
// and what is said aloud. rooms/chat and rooms/agent draw their threads with it.
import { PartGate } from "../parts/PartGate";
import look from "../look/look.module.css";
import { LogBox } from "./LogBox";
import type { ThreadLogProps } from "./props";
import { useAnnounce } from "./useAnnounce";

const WHAT = { chat: "chat", agent: "the agent thread" };

/** Lines above the log for what this PC couldn't read. */
function Unreadable({ skipped, isSeenUnchecked }: { skipped: number; isSeenUnchecked: boolean }) {
  return (
    <>
      {skipped > 0 && (
        <p className={look.line}>
          ? {skipped} {skipped === 1 ? "item" : "items"} in this thread couldn&apos;t be shown.
        </p>
      )}
      {isSeenUnchecked && <p className={look.line}>? Couldn&apos;t check who has seen this.</p>}
    </>
  );
}

function OpenLog(props: ThreadLogProps) {
  const { handle, thread } = props;
  const { messages, error, skipped, isSeenUnchecked } = handle.view;
  const said = useAnnounce(messages);
  return (
    <>
      <PartGate part={{ data: messages, error }} what={WHAT[thread]} onRetry={handle.refresh}>
        {(held) => (
          <>
            <Unreadable skipped={skipped} isSeenUnchecked={isSeenUnchecked} />
            <LogBox {...props} messages={held} />
          </>
        )}
      </PartGate>
      <span className="sr-only" role="status">
        {said}
      </span>
    </>
  );
}

/** The log of one thread. A new room or thread starts a new one, with nothing carried over. */
export function ThreadLog(props: ThreadLogProps) {
  return <OpenLog key={`${props.room} ${props.thread}`} {...props} />;
}
