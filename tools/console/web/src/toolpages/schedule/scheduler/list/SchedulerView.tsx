// The Scheduler sheet's content (ds7 2): the summary line, the toolbar, the writes-off note while
// the check fails, the scheduler's own error row, then the rows. The server made the rows and states; this side words them
// (times, actions, agent names), since only it has the clock and the agent tree. New and Edit
// swap the whole content for the form (the sheet's frame stays); closing brings the list back.
import { useEffect, useMemo } from "react";
import { CopyContextButton } from "../../../../context";
import { Button, Mark } from "../../../../ui";
import { useStore } from "../../../../state";
import { useTicker } from "../../../../time";
import type { ListState } from "../../../frame";
import { nameOfTree } from "../data/actionWords";
import {
  filterCounts,
  filterRows,
  pinFirst,
  SOURCE_FILTERS,
  STATE_FILTERS,
  STORAGE_KEYS,
  summaryLine,
} from "../data/listModel";
import type { SourceFilter, StateFilter } from "../data/listModel";
import { parseSchedulerView } from "../data/parse";
import type { ErrorRow, SchedulerCheck } from "../data/types";
import { profileFor, ScheduleForm } from "../form";
import { eventChoices } from "../form/events/model";
import styles from "./list.module.css";
import { RowList } from "./RowList";
import { sourceErrorContext } from "./scheduleContext";
import { Toolbar } from "./Toolbar";
import { formTitle, useFormFlow } from "./hooks/useFormFlow";
import { useNav } from "./hooks/useNav";
import { useRowActions } from "./hooks/useRowActions";
import { useStoredPick } from "./hooks/useStoredPick";

/** How often the row words (`next tomorrow 08:00`) are re-read against the clock. */
const NOW_TICK_MS = 30_000;

/** `Writes are off: <words>. Fix: <fix> Setup and tool rows are unaffected.` (no Fix part when none). */
function writesOffNotice({ words, fix }: SchedulerCheck): string {
  return `${words}.${fix ? ` Fix: ${fix}` : ""} Setup and tool rows are unaffected.`;
}

/** The scheduler's own error row: its words, `Check again` and Copy context. */
function SchedulerError({ error, onCheckAgain }: { error: ErrorRow; onCheckAgain: () => void }) {
  return (
    <div className={`${styles.notice} ${styles.errorBlock}`}>
      <p className={styles.errorRow}>
        <Mark shape="cross" />
        {error.error}
      </p>
      <div className={styles.errorActs}>
        <Button onClick={onCheckAgain}>Check again</Button>
        <CopyContextButton info={() => sourceErrorContext(error)} />
      </div>
    </div>
  );
}

/** The Scheduler sheet's content. */
export function SchedulerView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseSchedulerView(data), [data]);
  const { state: app } = useStore();
  const nameOf = useMemo(() => nameOfTree(app.agents.tree), [app.agents.tree]);
  const choices = useMemo(
    () => eventChoices(app.agents.tree, app.toolSwitches),
    [app.agents.tree, app.toolSwitches],
  );
  const now = new Date(useTicker(NOW_TICK_MS));
  const nav = useNav();
  // After a write the header's check words (`N schedules, next ...`) are re-run too.
  const actions = useRowActions(state.checkAgain);
  const flow = useFormFlow(state.checkAgain);
  const [source, setSource] = useStoredPick<SourceFilter>(
    STORAGE_KEYS.source,
    "all",
    SOURCE_FILTERS.map((option) => option.value),
  );
  const [stateFilter, setStateFilter] = useStoredPick<StateFilter>(
    STORAGE_KEYS.state,
    "all",
    STATE_FILTERS.map((option) => option.value),
  );

  // The scheduler's own error row sits above the toolbar's rows, never filtered away.
  const { schedulerError, rows } = useMemo(() => {
    const error = view.rows.find(
      (row): row is ErrorRow => row.kind === "error" && row.source === "scheduler",
    );
    return { schedulerError: error, rows: view.rows.filter((row) => row !== error) };
  }, [view]);
  const writesOff = view.check.ok ? undefined : view.check.words;
  const counts = useMemo(() => filterCounts(rows), [rows]);
  // A changed filter lets the saved row fall back into its place.
  const pickSource = (value: SourceFilter) => {
    flow.unpin();
    setSource(value);
  };
  const pickState = (value: StateFilter) => {
    flow.unpin();
    setStateFilter(value);
  };

  const form = flow.form;
  // The sheet's h2 names the open form, and the header names the sources that couldn't be read.
  const title = formTitle(form);
  const failed = view.failedSources.join("\n");
  const { setSheetHead } = state;
  useEffect(() => {
    setSheetHead({ title, notUpdating: failed === "" ? [] : failed.split("\n") });
  }, [setSheetHead, title, failed]);
  useEffect(() => () => setSheetHead(null), [setSheetHead]);
  // The status line sits at the same place in both layouts, so it stays mounted through the swap
  // and a screen reader hears the `✓ Saved` that arrives as the form closes.
  return (
    <div className={styles.list}>
      {form !== null ? (
        <ScheduleForm
          mode={form.mode}
          row={form.mode === "edit" ? form.row : undefined}
          profile={profileFor(form.mode === "edit" ? form.row : undefined, {
            agentName: form.mode === "edit" ? nameOf(form.row.agent ?? "") : "",
            platform: view.platform,
          })}
          view={view}
          choices={choices}
          onClose={flow.close}
          onSaved={flow.saved}
        />
      ) : (
        <>
          <p className={styles.summary}>{summaryLine(rows, now)}</p>
          <Toolbar
            writesOff={writesOff}
            source={source}
            state={stateFilter}
            counts={counts}
            onNew={flow.openNew}
            onSource={pickSource}
            onState={pickState}
          />
        </>
      )}
      <p role="status" className={styles.status}>
        {flow.status}
      </p>
      {form === null && (
        <>
          {writesOff !== undefined && (
            <p className={styles.notice}>
              <span className={styles.noticeLead}>
                <Mark shape="cross" /> Writes are off:
              </span>{" "}
              {writesOffNotice(view.check)}
            </p>
          )}
          {schedulerError && <SchedulerError error={schedulerError} onCheckAgain={state.refresh} />}
          {rows.length === 0 && !schedulerError ? (
            state.empty
          ) : (
            <RowList
              rows={pinFirst(filterRows(rows, source, stateFilter), flow.pinnedKey)}
              pinnedKey={flow.pinnedKey}
              onEdit={flow.openEdit}
              hasRows={rows.length > 0}
              now={now}
              nameOf={nameOf}
              actions={actions}
              nav={nav}
              writesOff={writesOff}
              platform={view.platform}
              onShowAll={() => {
                pickSource("all");
                pickState("all");
              }}
            />
          )}
        </>
      )}
    </div>
  );
}
