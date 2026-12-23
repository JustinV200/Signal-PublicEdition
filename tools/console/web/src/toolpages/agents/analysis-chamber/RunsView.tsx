// The analysis chamber's view (ds3 agents spec 3): a counts line, then every run newest
// first, twenty rows at a time. No runs reads the frame's empty words. Each row can be
// hidden (and unhidden); a bar above the rows has Hide all failed and Show hidden. Hiding is
// display only: it is kept in this browser and never touches a run or its files.
import { useId, useMemo, useState } from "react";
import type { ListState } from "../../frame";
import { HideBar } from "./hide/HideBar";
import { failedIds, splitRuns } from "./hide/hiddenRuns";
import { useHiddenRuns } from "./hide/useHiddenRuns";
import { parseRuns } from "./parse";
import { RunRow } from "./RunRow";
import { countsLine } from "./runWords";
import styles from "./chamber.module.css";
import { Button } from "../../../ui";

/** Rows shown at first and added by each `Show 20 more`. */
const PAGE_ROWS = 20;

/** The runs sheet's content. */
export function RunsView({ data, state }: { data: unknown; state: ListState }) {
  const runs = useMemo(() => parseRuns(data), [data]);
  const [shown, setShown] = useState(PAGE_ROWS);
  const [isShowingHidden, setIsShowingHidden] = useState(false);
  const { hidden, hide, unhide } = useHiddenRuns(runs);
  const toggleId = useId();
  if (runs.length === 0) return state.empty;
  const split = splitRuns(runs, hidden);
  const listed = isShowingHidden ? runs : split.shown;
  const failed = failedIds(split.shown);
  const hiddenNote =
    !isShowingHidden && split.hidden.length > 0 ? ` · ${split.hidden.length} hidden` : "";

  // The pressed row or button leaves the list, so focus goes to Show hidden, not the page top.
  const hideAndFocus = (ids: readonly string[]) => {
    hide(ids);
    requestAnimationFrame(() =>
      document.getElementById(toggleId)?.querySelector("button")?.focus(),
    );
  };

  return (
    <div className={styles.runs}>
      <p className={styles.counts}>
        {listed.length === 0
          ? `All ${runs.length} runs are hidden.`
          : countsLine(listed) + hiddenNote}
      </p>
      <HideBar
        failedCount={failed.length}
        hiddenCount={split.hidden.length}
        isShowingHidden={isShowingHidden}
        onHideFailed={() => hideAndFocus(failed)}
        onToggleHidden={() => setIsShowingHidden((on) => !on)}
        toggleId={toggleId}
      />
      <ul className={styles.rows}>
        {listed.slice(0, shown).map((run) => (
          <RunRow
            key={run.runId}
            run={run}
            state={state}
            isHidden={hidden.has(run.runId)}
            onHide={() => hideAndFocus([run.runId])}
            onUnhide={() => {
              unhide(run.runId);
              // The last hidden run is back: stop showing hidden so the next Hide removes the row.
              if (split.hidden.length === 1) setIsShowingHidden(false);
            }}
          />
        ))}
      </ul>
      {listed.length > shown && (
        <p>
          <Button onClick={() => setShown((count) => count + PAGE_ROWS)}>Show 20 more</Button>
        </p>
      )}
    </div>
  );
}
