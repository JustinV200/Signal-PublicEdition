// RECENT ACTIVITY (ds3 frame spec 3.5): the console's per-tool log, newest first,
// as `HH:MM  kind  text` rows (an older row shows its day) on the voice feed's grid. 20 rows come with the
// page; `Show 20 more` reads older ones. Everything in a row is text from a tool
// or an agent, so it is rendered as text, never markup. A page may filter the rows (mail: by
// account and direction): the filter's words show under the heading, and rows that don't pass
// are left out; `Show 20 more` still pages the unfiltered log.
import { useState, useSyncExternalStore } from "react";
import { getToolPage } from "../../../api";
import type { PartState } from "../data/mergeRead";
import { appendActivity } from "../data/pageStore";
import { EmptyState } from "../../../empty";
import { formatClock, formatDayLabel, isSameDay } from "../../../time";
import { Button, Mark } from "../../../ui";
import type { ActivityFilterSource } from "../..";
import styles from "./sheet.module.css";
import type { ActivityPage } from "../../../api";

interface ActivityPanelProps {
  tool: string;
  name: string;
  part: PartState<ActivityPage>;
  /** Epoch ms, for the day words on rows older than today. */
  now: number;
  /** The page's own filter on the rows, if it has one. */
  filter?: ActivityFilterSource;
}

const NO_SUBSCRIBE = () => () => {};
const NO_FILTER = () => null;

/** `14:02` for a row from today; an older row says its day (`yesterday`, `Mon 13 Oct`), so the list reads in order. */
function rowTime(at: string, now: number): string {
  return isSameDay(at, now) ? formatClock(at) : formatDayLabel(at, now);
}

/** The activity section. */
export function ActivityPanel({ tool, name, part, now, filter }: ActivityPanelProps) {
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [moreError, setMoreError] = useState<string | null>(null);
  const current = filter?.current ?? NO_FILTER;
  const active = useSyncExternalStore(filter?.subscribe ?? NO_SUBSCRIBE, current, current);
  const rows = part.data?.rows ?? [];
  // shortcut: the filter runs on the loaded rows, so a page of 20 can show few; Show 20 more
  // keeps paging the unfiltered log. Upgrade to a server-side filter if that ever bites.
  const shown = active ? rows.filter(active.keep) : rows;
  const oldest = rows.at(-1)?.at;

  const showMore = async () => {
    if (!oldest) return;
    setIsLoadingMore(true);
    setMoreError(null);
    try {
      const older = (await getToolPage(tool, ["activity"], oldest)).activity;
      if (older?.ok) appendActivity(tool, older.data, oldest);
      else setMoreError(older?.error.error ?? "no answer");
    } catch (failure) {
      setMoreError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setIsLoadingMore(false);
    }
  };

  return (
    <section className={`panel ${styles.activity}`} aria-labelledby="frame-activity-h">
      <h2 id="frame-activity-h" className={`hud-label ${styles.activityHead}`}>
        Recent activity
      </h2>
      {active && <p className={styles.activityFilter}>Showing {active.words}</p>}
      {part.error && (
        <p className={styles.bad}>
          <Mark shape="cross" /> Couldn&apos;t read the activity: {part.error.error}
        </p>
      )}
      {rows.length === 0 && !part.error ? (
        <EmptyState label="Nothing yet">When you or Claude use {name}, it shows here.</EmptyState>
      ) : active && rows.length > 0 && shown.length === 0 ? (
        <EmptyState label={`Nothing for ${active.words}`}>
          Rows that name no account or direction show under All accounts and Both.
        </EmptyState>
      ) : (
        <ul className={styles.log}>
          {shown.map((row, index) => (
            <li key={`${row.at}-${index}`} className={index === 0 ? "anim-rise" : undefined}>
              <time
                className={styles.logTime}
                dateTime={row.at}
                title={`${formatDayLabel(row.at, now)} ${formatClock(row.at)}`}
              >
                {rowTime(row.at, now)}
              </time>
              <span className={styles.logKind}>{row.kind}</span>
              <span className={styles.logText}>{row.text}</span>
            </li>
          ))}
        </ul>
      )}
      {part.data?.more && (
        <div className={styles.more}>
          <Button onClick={() => void showMore()} pending={isLoadingMore}>
            Show 20 more
          </Button>
          {moreError && <span className={styles.bad}>failed: {moreError}</span>}
        </div>
      )}
    </section>
  );
}
