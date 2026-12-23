// The voice feed (ds6 spec 1): newest at the bottom in a box that scrolls on its own past 14
// rows and follows the bottom while the reader is there; scrolled up, `↓ N new` under the box
// jumps back. A hub started outside the console has no readable log, so the box is replaced by
// a sentence saying so. Empty is the frame's empty state.
import { useRef, useState } from "react";
import type { VoiceEvent } from "../../../api";
import { NewPill, useFollow } from "../../../scroll";
import { toMs } from "../../../time";
import type { ListState } from "../../frame";
import { FeedRow } from "./FeedRow";
import styles from "./audiohub.module.css";

const EXTERNAL_LINE =
  "Voice was started outside the console, so its feed isn't readable here. Stop voice, then Start voice, and the feed shows.";

interface VoiceFeedProps {
  feed: readonly VoiceEvent[];
  startedBy: string | null | undefined;
  empty: ListState["empty"];
}

/** The feed, or why there is none. */
export function VoiceFeed({ feed, startedBy, empty }: VoiceFeedProps) {
  const boxRef = useRef<HTMLDivElement>(null);
  const [mountedAt] = useState(() => Date.now());
  const follow = useFollow(boxRef, feed.length);
  if (startedBy === "external") return <p className={styles.quiet}>{EXTERNAL_LINE}</p>;
  return (
    <>
      {feed.length === 0 && empty}
      <div ref={boxRef} className={styles.feedBox} hidden={feed.length === 0}>
        <div className={styles.feed}>
          {feed.map((event) => (
            <FeedRow key={event.id} event={event} live={toMs(event.at) >= mountedAt} />
          ))}
        </div>
      </div>
      <NewPill count={follow.newCount} onClick={follow.jumpToBottom} />
    </>
  );
}
