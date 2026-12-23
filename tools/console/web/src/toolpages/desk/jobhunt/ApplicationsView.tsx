// The job hunt view (ds5 2): the run line, the questions waiting on an answer, the run log while a run goes, then the applications
// newest first (20, then `Show 20 more`). A CSV that couldn't be read shows the frame's error
// block above the rows that did parse. No rows reads the page's empty words under the run line.
import { useMemo } from "react";
import { partError } from "../../../api";
import { ListStateBlock } from "../../frame";
import type { ListState } from "../../frame";
import styles from "../desk.module.css";
import { useShowMore } from "../shared";
import { ApplicationRow } from "./ApplicationRow";
import own from "./jobhunt.module.css";
import { last7Words } from "./jobhuntWords";
import { parseJobhuntView } from "./parse";
import { QuestionsSection } from "./questions/QuestionsSection";
import { RunLine } from "./RunLine";
import { JobhuntSettings } from "./settings/JobhuntSettings";

const FIRST_ROWS = 20;
const CSV_FIX = "Fix the row in life/areas/job-search/applications.csv, then Check again.";

/** Today as `YYYY-MM-DD` in the browser's own zone. */
const todayIso = () => new Date().toLocaleDateString("en-CA");

/** The job hunt sheet's content. */
export function ApplicationsView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseJobhuntView(data), [data]);
  const { shown, button } = useShowMore(view?.applications.rows.length ?? 0, FIRST_ROWS);
  if (!view) return state.empty;
  const { rows, error, last7 } = view.applications;
  const today = todayIso();
  return (
    <div className={styles.view}>
      <RunLine view={view} state={state} />
      <QuestionsSection view={view} state={state} />
      <JobhuntSettings />
      {view.log && (
        <section className={styles.block}>
          <h3 className={styles.subhead}>
            Run log <code>· .logs/{view.log.name}</code>
          </h3>
          <pre className={own.log}>{view.log.tail.join("\n")}</pre>
        </section>
      )}
      {error && (
        <ListStateBlock
          kind="error"
          name="Job hunt"
          error={partError(error, CSV_FIX)}
          onCheckAgain={state.refresh}
        />
      )}
      {rows.length === 0 && !error && state.empty}
      {rows.length > 0 && (
        <section className={styles.block}>
          <h3 className={styles.subhead}>Applications · {last7Words(last7)}</h3>
          <ul className={styles.rows}>
            {rows.slice(0, shown).map((row, index) => (
              <ApplicationRow key={`${row.date}-${row.company}-${index}`} row={row} today={today} />
            ))}
          </ul>
          {button}
        </section>
      )}
    </div>
  );
}
