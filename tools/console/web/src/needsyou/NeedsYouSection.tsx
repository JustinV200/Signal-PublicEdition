// Home's Needs you region: the brief's open waits, each with its answer controls, plus bulk
// Done and Snooze, one result line (with Undo) and Hide. Nothing waiting and no recent result
// leaves only an empty live region, so Home looks as before. State lives here; the data
// comes from the feed (feed/useNeedsYouFeed).
import { useId, useState } from "react";
import { useAgentCall } from "../agents";
import { markNeedsDone, snoozeNeeds, undoNeeds } from "../api";
import type { AnswerReply, BulkReply, NeedItem, SnoozePreset } from "../api";
import { useTicker } from "../time";
import { Button, Mark } from "../ui";
import { BulkBar } from "./BulkBar";
import { refreshNeedsYou, useNeedsYou } from "./feed/useNeedsYouFeed";
import { NeedRow } from "./NeedRow";
import styles from "./needsyou.module.css";
import { ResultLine } from "./ResultLine";
import { useHidden } from "./useHidden";
import { useResultLine } from "./useResultLine";
import { answerResultWords, bulkResultWords, headWords } from "./words";

/** Rows shown before `Show N more`. */
const SHOWN_FIRST = 8;
/** How often ages and the snooze labels re-read the clock. */
const TICK_MS = 30_000;

/** What the region takes: `className` is Home's grid cell; `isFolded` is the fold, not kept. */
interface NeedsYouSectionProps {
  className?: string;
  /** Starts folded to the head line; Show opens it for now, and nothing is written to storage. */
  isFolded?: boolean;
}

/** The Needs you region. */
export function NeedsYouSection({ className, isFolded = false }: NeedsYouSectionProps) {
  const { data, error } = useNeedsYou();
  const now = useTicker(TICK_MS);
  const bulk = useAgentCall();
  const { result, show } = useResultLine();
  const [isHidden, setHidden] = useHidden(isFolded);
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [showAll, setShowAll] = useState(false);
  const listId = useId();

  const items = data?.items ?? [];
  const chosen = items.filter((item) => selected.has(item.ref)).map((item) => item.ref);
  const hasNothing = items.length === 0 && !result && !(error && !data);
  if (hasNothing)
    return (
      <div className={className}>
        <div role="status" className="sr-only" />
      </div>
    );

  const toggle = (ref: string) =>
    setSelected((was) => {
      const next = new Set(was);
      if (!next.delete(ref)) next.add(ref);
      return next;
    });
  const finished = (kind: "done" | "snooze", reply: BulkReply) => {
    show(bulkResultWords(kind, reply, now), reply.changed.length > 0 ? reply.op : null);
    setSelected(new Set());
    refreshNeedsYou();
  };
  const answered = (item: NeedItem, reply: AnswerReply, value: string, agentName: string) => {
    show(answerResultWords(reply, value, agentName || reply.agent || "the agent", item.source));
    refreshNeedsYou();
  };
  const done = () => bulk.run(() => markNeedsDone(chosen).then((reply) => finished("done", reply)));
  const snooze = (preset: SnoozePreset) =>
    bulk.run(() => snoozeNeeds(chosen, preset).then((reply) => finished("snooze", reply)));
  const undo = (op: string) =>
    bulk.run(() =>
      undoNeeds(op).then((reply) => {
        show(bulkResultWords("undo", reply, now));
        refreshNeedsYou();
      }),
    );

  const rows = showAll ? items : items.slice(0, SHOWN_FIRST);
  const isAllChosen = items.length > 0 && chosen.length === items.length;
  return (
    <div className={className}>
      <section className={styles.section} aria-label="Needs you from the brief">
        <div className={styles.head}>
          <h2 className={styles.heading}>
            <Mark shape="diamond" /> {data ? headWords(data, now) : "Waiting on you"}
            {error && data && <span className={styles.stale}> · Not updating: {error}</span>}
          </h2>
          {chosen.length > 0 ? (
            <BulkBar
              count={chosen.length}
              now={now}
              isPending={bulk.isPending}
              onDone={done}
              onSnooze={snooze}
              onClear={() => setSelected(new Set())}
            />
          ) : (
            <div className={styles.tools}>
              {!isHidden && items.length > 0 && (
                <label>
                  <input
                    type="checkbox"
                    checked={isAllChosen}
                    onChange={() =>
                      setSelected(new Set(isAllChosen ? [] : items.map((i) => i.ref)))
                    }
                  />{" "}
                  Select all
                </label>
              )}
              <Button expanded={!isHidden} controls={listId} onClick={() => setHidden(!isHidden)}>
                {isHidden ? "Show" : "Hide"}
              </Button>
            </div>
          )}
        </div>
        {error && !data && (
          <p role="alert" className={styles.error}>
            <span>
              <Mark shape="cross" /> Couldn't read the brief's waits: {error}
            </span>
            <Button onClick={refreshNeedsYou}>Try again</Button>
          </p>
        )}
        {bulk.error && (
          <p role="alert" className={styles.error}>
            <span>
              <Mark shape="cross" /> Not done: {bulk.error}
            </span>
          </p>
        )}
        <ResultLine result={result} isPending={bulk.isPending} onUndo={undo} />
        {!isHidden && (
          <>
            <ul id={listId} className={styles.list}>
              {rows.map((item) => (
                <NeedRow
                  key={item.ref}
                  item={item}
                  now={now}
                  isSelected={selected.has(item.ref)}
                  onToggle={toggle}
                  onAnswered={answered}
                  onClosed={(reply) => finished("done", reply)}
                />
              ))}
            </ul>
            {!showAll && items.length > SHOWN_FIRST && (
              <Button onClick={() => setShowAll(true)}>
                Show {items.length - SHOWN_FIRST} more
              </Button>
            )}
            {data && data.more > 0 && <p className={styles.hint}>and {data.more} more not shown</p>}
          </>
        )}
      </section>
    </div>
  );
}
