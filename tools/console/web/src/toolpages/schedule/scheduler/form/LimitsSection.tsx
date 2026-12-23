// The Limits section (ds7 3.6): most runs an hour, when to stop (never, on a date, after N runs)
// and the two pause switches. The scheduler checks every value again; its words win.
import { Switch } from "../../../../ui";
import { Field, fieldAria } from "./Field";
import type { SectionProps } from "./Field";
import type { StopKind } from "./model/draft";
import { LockedSection } from "./sources";
import styles from "./form.module.css";

/** Limits; `globalRunsPerHour` is the scheduler's own cap, for the hint. */
export function LimitsSection({
  draft,
  set,
  errors,
  globalRunsPerHour,
  lockedReason,
}: SectionProps & { globalRunsPerHour: number; lockedReason?: string }) {
  const pickStop = (stop: StopKind) => set({ stop });
  const stopError = errors.endDate ?? errors.maxRuns;
  return (
    <LockedSection id="sched-limits" legend="Limits" lockedReason={lockedReason}>
      <Field
        id="sched-per-hour"
        label="Most runs an hour"
        hint={`Empty: no limit of its own. At most ${globalRunsPerHour}, the most the scheduler runs in an hour across all schedules.`}
        error={errors.maxPerHour}
      >
        <input
          id="sched-per-hour"
          type="number"
          min={1}
          max={globalRunsPerHour}
          className={styles.number}
          value={draft.maxPerHour}
          onChange={(event) => set({ maxPerHour: event.target.value })}
          {...fieldAria("sched-per-hour", errors.maxPerHour, true)}
        />
      </Field>
      <Field id="sched-stop" label="Stop" error={stopError} isGroup>
        <label className={styles.check}>
          <input
            type="radio"
            name="sched-stop"
            checked={draft.stop === "never"}
            onChange={() => pickStop("never")}
          />
          never
        </label>
        <label className={styles.check}>
          <input
            type="radio"
            name="sched-stop"
            checked={draft.stop === "on"}
            onChange={() => pickStop("on")}
          />
          on
        </label>
        <input
          type="date"
          aria-label="stop on"
          className={styles.input}
          {...fieldAria("sched-stop", errors.endDate, false)}
          value={draft.endDate}
          onChange={(event) => set({ endDate: event.target.value, stop: "on" })}
        />
        <label className={styles.check}>
          <input
            type="radio"
            name="sched-stop"
            checked={draft.stop === "after"}
            onChange={() => pickStop("after")}
          />
          after
        </label>
        <input
          type="number"
          min={1}
          aria-label="stop after N runs"
          className={styles.number}
          {...fieldAria("sched-stop", errors.maxRuns, false)}
          value={draft.maxRuns}
          onChange={(event) => set({ maxRuns: event.target.value, stop: "after" })}
        />
        <span className={styles.inline}>runs</span>
      </Field>
      <Field
        id="sched-pause-sleep"
        label="Pause during sleep mode"
        error={errors.pauseSleep}
        isGroup
      >
        <Switch
          label="Pause during sleep mode"
          isOn={draft.pauseSleep}
          onChange={(isOn) => set({ pauseSleep: isOn })}
          {...fieldAria("sched-pause-sleep", errors.pauseSleep, false)}
        />
      </Field>
      <Field id="sched-pause-away" label="Pause during away mode" error={errors.pauseAway} isGroup>
        <Switch
          label="Pause during away mode"
          isOn={draft.pauseAway}
          onChange={(isOn) => set({ pauseAway: isOn })}
          {...fieldAria("sched-pause-away", errors.pauseAway, false)}
        />
      </Field>
    </LockedSection>
  );
}
