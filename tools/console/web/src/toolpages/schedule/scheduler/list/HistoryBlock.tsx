// A row's run history (ds7 4), opened under the row: `RUN HISTORY · <name>`, then the runs
// newest first as time, result (mark and word), the daemon's reason as text, `(was <trigger>)`
// when an edit changed the trigger since, the event that fired it (title, payload as text), and
// a link to what the run made. Twenty runs, then `Show 20 more` while the last read came back
// full. All text is text, never HTML.
import { useEffect, useState } from "react";
import { getHistory } from "../../../../api/scheduler";
import type { HistoryRun, RunLink } from "../../../../api/scheduler";
import { Button, Mark } from "../../../../ui";
import { RESULT_LOOK } from "../data/rowWords";
import type { ScheduleRow } from "../data/types";
import { consoleClockWords, historyTime } from "../data/whenWords";
import { RunEvent } from "./RunEvent";
import styles from "./history.module.css";
import type { Nav } from "./hooks/useNav";

/** Runs read at first, and added by each `Show 20 more`. */
const PAGE_RUNS = 20;

/** The link's button words: `Open Main in Home`, `Open in Home`, `Open in the brief`. */
function linkWords(link: RunLink): string {
  if (link.kind === "brief") return "Open in the brief";
  return link.name ? `Open ${link.name} in Home` : "Open in Home";
}

type Read =
  | { status: "reading" }
  | { status: "failed"; error: string }
  | { status: "ok"; runs: HistoryRun[]; limit: number };

/** The history block for the saved item behind `row`. */
export function HistoryBlock({ row, now, nav }: { row: ScheduleRow; now: Date; nav: Nav }) {
  const [limit, setLimit] = useState(PAGE_RUNS);
  const [attempt, setAttempt] = useState(0);
  const [read, setRead] = useState<Read>({ status: "reading" });
  const itemId = row.itemId ?? "";

  useEffect(() => {
    let isCurrent = true;
    getHistory(itemId, limit).then(
      (runs) => isCurrent && setRead({ status: "ok", runs, limit }),
      (error: unknown) =>
        isCurrent &&
        setRead({
          status: "failed",
          error: error instanceof Error ? error.message : String(error),
        }),
    );
    return () => {
      isCurrent = false;
    };
  }, [itemId, limit, attempt]);

  const name = row.name || row.triggerWords;
  return (
    <div className={`anim-row ${styles.hist}`} role="region" aria-label={`Run history: ${name}`}>
      <span className={`hud-label ${styles.label}`}>Run history · {name}</span>
      {read.status === "reading" && <p className={styles.reading}>Reading history…</p>}
      {read.status === "failed" && (
        <p className={styles.failed}>
          <span>
            <Mark shape="cross" /> Couldn&apos;t read the history: {read.error}
          </span>
          <Button
            onClick={() => {
              setRead({ status: "reading" });
              setAttempt((count) => count + 1);
            }}
          >
            Check again
          </Button>
        </p>
      )}
      {read.status === "ok" && read.runs.length === 0 && <p className={styles.none}>no runs yet</p>}
      {read.status === "ok" && read.runs.length > 0 && (
        <>
          <ul className={styles.runs}>
            {[...read.runs].reverse().map((run) => (
              <li key={`${run.at}-${run.itemId}`} className={styles.run}>
                <time className={styles.time} dateTime={run.at}>
                  {historyTime(run.at, now)}
                </time>
                <RunResultWord run={run} />
                <div className={styles.why}>
                  <span>{run.reason}</span>
                  {run.trigger && consoleClockWords(run.trigger) !== row.triggerWords && (
                    <span className={styles.was}>(was {consoleClockWords(run.trigger)})</span>
                  )}
                  {run.event && <RunEvent event={run.event} />}
                  {run.link && <RunLinkButton link={run.link} nav={nav} />}
                </div>
              </li>
            ))}
          </ul>
          {read.runs.length >= read.limit && (
            <Button onClick={() => setLimit((count) => count + PAGE_RUNS)}>Show 20 more</Button>
          )}
        </>
      )}
    </div>
  );
}

function RunResultWord({ run }: { run: HistoryRun }) {
  const look = run.result ? RESULT_LOOK[run.result] : null;
  if (!look) return <span />;
  return (
    <span className={`${styles.result} ${look.isBad ? styles.bad : ""}`}>
      <Mark shape={look.shape} />
      {look.word}
    </span>
  );
}

function RunLinkButton({ link, nav }: { link: RunLink; nav: Nav }) {
  return (
    <Button onClick={() => (link.kind === "brief" ? nav.openBrief() : nav.openAgent(link.id))}>
      {linkWords(link)}
    </Button>
  );
}
