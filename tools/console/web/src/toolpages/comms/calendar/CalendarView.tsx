// The calendar page's view (ds4 comms spec 2): a summary, a line for a skipped calendar, then
// the days. When Google fails the cache's rows still show under `Not updating`, with the
// failure's words and fix above them; when Google is slow, one line says so.
import { useMemo } from "react";
import { partError } from "../../../api";
import { Mark } from "../../../ui";
import type { ListState } from "../../frame";
import { ListStateBlock } from "../../frame";
import { clockOf, styles as common, useNow } from "../shared";
import { calendarSummary, groupByDay } from "./agendaWords";
import { EventRow } from "./EventRow";
import { parseCalendar } from "./parse";
import type { CalendarData } from "./parse";
import styles from "./calendar.module.css";

/** The block above the rows when the live read didn't work. */
function NotUpdating({ view, state }: { view: CalendarData; state: ListState }) {
  const error = view.liveError;
  if (!error) return null;
  const cacheTime = view.cacheUpdated ? clockOf(view.cacheUpdated) : "";
  if (error.kind === "slow") {
    return (
      <p className={styles.notice}>
        <Mark shape="half" /> Not updating: {error.words}; the cache from {cacheTime} is shown
      </p>
    );
  }
  const fix = `Sign in again; the cached agenda from ${cacheTime} is shown meanwhile.`;
  return (
    <>
      <ListStateBlock
        kind="error"
        name="Calendar"
        error={partError(error.words, fix, error.command ?? "")}
        onCheckAgain={state.refresh}
      />
      <p className={styles.notice}>
        <Mark shape="half" /> Not updating
      </p>
    </>
  );
}

/** The sheet's content. */
export function CalendarView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseCalendar(data), [data]);
  const now = useNow();
  const days = groupByDay(view.events, now);
  const skipped = view.sync?.skipped ?? [];
  return (
    <div className={common.view}>
      <NotUpdating view={view} state={state} />
      <p className={common.summary}>{calendarSummary(view)}</p>
      {skipped.length > 0 && (
        <p className={styles.notice}>
          <span className={common.warnline}>
            <Mark shape="half" /> {skipped.length} {skipped.length === 1 ? "calendar" : "calendars"}{" "}
            skipped: {skipped.join(", ")}
          </span>
          <span className={common.quiet}>
            Google refused it on the last sync; its events may be missing.
          </span>
        </p>
      )}
      {days.length === 0 && state.empty}
      {days.map((day) => (
        <section key={day.key} className={styles.day}>
          <h3 className={styles.dayHead}>{day.head}</h3>
          <ul className={styles.events}>
            {day.events.map((event, index) => (
              <EventRow key={index} event={event} now={now} state={state} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
