// The brief page's view (ds4 comms spec 5): the You line, a summary, the non-empty sections in
// the brief's order with their counts, the stale waits in a closed disclosure (not counted),
// and `Got it, all seen`. With nothing to show it is the You line and the frame's empty words,
// plus the line saying what was just marked seen.
import { useMemo, useState } from "react";
import { Mark } from "../../../ui";
import type { ListState } from "../../frame";
import { StateTag, styles, useNow } from "../shared";
import { newCount, SECTIONS, youLook } from "./briefWords";
import { EntryRow } from "./EntryRow";
import { GotIt } from "./GotIt";
import { parseBrief } from "./parse";
import type { BriefData } from "./parse";
import brief from "./brief.module.css";

/** `You  ● Here · away mode off`, then where the away switch is. */
function YouLine({ view }: { view: BriefData }) {
  const look = youLook(view.you);
  return (
    <p className={brief.you}>
      <b>You</b> <StateTag shape={look.shape} word={look.word} />
      <span className={styles.quiet}>· {look.facts}</span>
      <span className={styles.quiet}>
        · I&apos;m away / I&apos;m back are in Settings &gt; Advanced
      </span>
    </p>
  );
}

/** The stale waits, folded away: untouched for a while, so not counted as needing you. */
function StaleList({ view, now, state }: { view: BriefData; now: number; state: ListState }) {
  const more = view.staleCount - view.stale.length;
  return (
    <details>
      <summary className={brief.head}>
        Stale {view.staleCount} · untouched {view.staleAfterDays}+ days, not counted
      </summary>
      <ul className={styles.rows}>
        {view.stale.map((entry) => (
          <EntryRow
            key={entry.seq}
            entry={entry}
            isSeen={entry.seq <= view.through}
            now={now}
            state={state}
          />
        ))}
      </ul>
      {more > 0 && <p className={styles.quiet}>…and {more} more</p>}
    </details>
  );
}

/** The sheet's content. */
export function BriefView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseBrief(data), [data]);
  const now = useNow();
  const [markedThrough, setMarkedThrough] = useState<number | null>(null);
  const onMarked = (through: number) => {
    setMarkedThrough(through);
    state.refresh();
  };
  return (
    <div className={styles.view}>
      <YouLine view={view} />
      {view.entries.length === 0 && view.staleCount === 0 ? (
        state.empty
      ) : (
        <>
          <p className={styles.summary}>
            {newCount(view)} new since you last looked · {view.needsYou} waiting · {view.staleCount}{" "}
            stale · the same brief a session gets on &ldquo;brief me&rdquo;
          </p>
          {SECTIONS.map(([kind, head]) => {
            const rows = view.entries.filter((entry) => entry.kind === kind);
            if (rows.length === 0) return null;
            return (
              <section key={kind}>
                <h3 className={brief.head}>
                  {head} <span className={styles.quiet}>{rows.length}</span>
                </h3>
                <ul className={styles.rows}>
                  {rows.map((entry) => (
                    <EntryRow
                      key={entry.seq}
                      entry={entry}
                      isSeen={entry.kind === "waiting" && entry.seq <= view.through}
                      now={now}
                      state={state}
                    />
                  ))}
                </ul>
              </section>
            );
          })}
          {view.staleCount > 0 && <StaleList view={view} now={now} state={state} />}
          <GotIt view={view} onMarked={onMarked} />
        </>
      )}
      {markedThrough !== null && (
        <p className={`${styles.quiet} ${brief.marked}`}>
          <Mark shape="check" /> Marked seen through seq {markedThrough} just now.
        </p>
      )}
    </div>
  );
}
