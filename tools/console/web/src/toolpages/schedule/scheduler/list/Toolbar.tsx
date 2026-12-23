// The list's toolbar (ds7 2.1): `New` (primary) on the left; on the right the Source and State
// filters as labelled Selects, each option carrying its count. While writes are off `New`
// is disabled with the health check's words as its quiet reason. `New` sits in a span named
// `sched-new` so focus can return to it when the form closes (the shared Button has no id).
import { Button, Select } from "../../../../ui";
import { SOURCE_FILTERS, STATE_FILTERS } from "../data/listModel";
import type { SourceFilter, StateFilter } from "../data/listModel";
import { NEW_ID } from "./hooks/openerIds";
import styles from "./list.module.css";

interface ToolbarProps {
  /** The health check's words while writes are off; undefined while they're on. */
  writesOff: string | undefined;
  source: SourceFilter;
  state: StateFilter;
  onNew: () => void;
  counts: { source: Record<SourceFilter, number>; state: Record<StateFilter, number> };
  onSource: (source: SourceFilter) => void;
  onState: (state: StateFilter) => void;
}

/** New and the two filters. */
export function Toolbar({
  writesOff,
  source,
  state,
  counts,
  onNew,
  onSource,
  onState,
}: ToolbarProps) {
  return (
    <div className={styles.toolbar}>
      <span id={NEW_ID} className={styles.opener}>
        <Button primary quietReason={writesOff} onClick={onNew}>
          New
        </Button>
      </span>
      <span className={styles.filters}>
        <label className={styles.pick}>
          <span>Source</span>
          <Select
            id="sched-filter-source"
            className={styles.compact}
            options={SOURCE_FILTERS.map(({ value, word }) => ({
              value,
              label: value === "all" ? word : `${word} (${counts.source[value]})`,
            }))}
            value={source}
            onChange={(value) => onSource(value as SourceFilter)}
          />
        </label>
        <label className={styles.pick}>
          <span>State</span>
          <Select
            id="sched-filter-state"
            className={styles.compact}
            options={STATE_FILTERS.map(({ value, word }) => ({
              value,
              label: value === "all" ? word : `${word} (${counts.state[value]})`,
            }))}
            value={state}
            onChange={(value) => onState(value as StateFilter)}
          />
        </label>
      </span>
    </div>
  );
}
