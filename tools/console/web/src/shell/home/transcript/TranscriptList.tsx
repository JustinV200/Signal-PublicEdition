// The transcript's scrolling list: the prompt, then every step, with `Show earlier` and the
// live or finished line on top. It follows the end while the reader is there (a pill counts the
// steps that arrived below otherwise, and a hidden status line tells a screen reader). All text
// is shown as plain text by `TranscriptEntry`.
import { useLayoutEffect, useRef } from "react";
import type { SubagentNode, TranscriptEntry as Entry } from "../../../api";
import { StateLabel, subagentStateLook } from "../../../agents";
import { NewPill, useFollow } from "../../../scroll";
import { Button, Mark } from "../../../ui";
import { TranscriptEntry } from "./TranscriptEntry";
import styles from "./transcript.module.css";
import { errorWords, FINISHED_WORDS, LIVE_WORDS } from "./transcriptWords";
import type { TranscriptHandle } from "./useTranscript";
import { useNewStepsStatus } from "./useNewStepsStatus";

interface TranscriptListProps {
  handle: TranscriptHandle;
  sub: SubagentNode;
  isRunning: boolean;
}

/** The index of the last `text` entry (the final report of a finished subagent), or -1. */
function lastTextIndex(entries: Entry[]): number {
  for (let i = entries.length - 1; i >= 0; i--) if (entries[i]?.kind === "text") return i;
  return -1;
}

/** The top line: live (triangle) while it runs, else how it ended (shape and word). */
function EndLine({ sub, isRunning }: { sub: SubagentNode; isRunning: boolean }) {
  if (isRunning)
    return (
      <p className={styles.live}>
        <Mark shape="triangle" /> {LIVE_WORDS}
      </p>
    );
  if (sub.state === "done")
    return (
      <p className={styles.live}>
        <Mark shape="check" /> {FINISHED_WORDS}
      </p>
    );
  return (
    <p className={styles.live}>
      <StateLabel look={subagentStateLook(sub.state)} />
    </p>
  );
}
/** The list, its edge lines and the follow pill. */
export function TranscriptList({ handle, sub, isRunning }: TranscriptListProps) {
  const { view, showEarlier, isEarlierPending, retry } = handle;
  const scrollRef = useRef<HTMLDivElement>(null);
  const anchor = useRef<{ height: number; top: number } | null>(null);
  const follow = useFollow(scrollRef, view.tailCount);
  const status = useNewStepsStatus(follow.newCount);
  const finalAt = view.finished || sub.state === "done" ? lastTextIndex(view.entries) : -1;

  // An older page grows the list above the reader: keep what they were looking at where it was.
  useLayoutEffect(() => {
    const el = scrollRef.current;
    if (!el || !anchor.current) return;
    el.scrollTop = anchor.current.top + (el.scrollHeight - anchor.current.height);
    anchor.current = null;
  }, [view.start]);

  const onShowEarlier = () => {
    const el = scrollRef.current;
    if (el) anchor.current = { height: el.scrollHeight, top: el.scrollTop };
    showEarlier();
  };

  // The button leaves with the last older page: if it had focus, the scroller takes it, not the page.
  useLayoutEffect(() => {
    if (!view.hasEarlier && document.activeElement === document.body)
      scrollRef.current?.focus({ preventScroll: true });
  }, [view.hasEarlier]);

  // Keys are the log offset plus which entry of that line, stable as pages come and go.
  const seen = new Map<number, number>();
  const rows = (view.prompt ? [view.prompt, ...view.entries] : view.entries).map((entry) => {
    const nth = seen.get(entry.offset) ?? 0;
    seen.set(entry.offset, nth + 1);
    return { entry, key: `${entry.offset}-${nth}` };
  });

  return (
    <div
      ref={scrollRef}
      className={styles.scroller}
      tabIndex={0}
      role="region"
      aria-label="Subagent transcript"
    >
      <div className={styles.top}>
        {view.hasEarlier && (
          <Button pending={isEarlierPending} onClick={onShowEarlier}>
            Show earlier
          </Button>
        )}
        <EndLine sub={sub} isRunning={isRunning} />
      </div>
      {view.error && (
        <p role="alert" className={styles.error}>
          {errorWords(view.error, isRunning)}
          {!isRunning && <Button onClick={retry}>Try again</Button>}
        </p>
      )}
      <ol
        className={styles.list}
        aria-label={`Transcript of ${view.description || sub.description}`}
      >
        {rows.map(({ entry, key }) => (
          <TranscriptEntry
            key={key}
            entry={entry}
            isFinalReport={entry === view.entries[finalAt]}
          />
        ))}
      </ol>
      <NewPill count={follow.newCount} onClick={follow.jumpToBottom} />
      <p className="sr-only" role="status">
        {status}
      </p>
    </div>
  );
}
