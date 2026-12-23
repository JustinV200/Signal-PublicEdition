// The fields of the chosen time schedule (ds7 3.2): date and time, Repeat every, the time of day,
// the day boxes (with Weekdays), the day of the month and the cron box. Split from the Trigger
// section; `TimesField` replaces the one Time box for a setup task that runs at several times.
import { Button, Select } from "../../../../../ui";
import { Field, fieldAria } from "../Field";
import type { SectionProps } from "../Field";
import { WEEKDAY_KEYS, WEEKDAY_LABELS } from "../model/draft";
import type { FormDraft } from "../model/draft";
import { TimesField } from "./TimesField";
import styles from "../form.module.css";

/** Monday to Friday are the first five of `WEEKDAY_KEYS`. */
const WEEKDAYS_COUNT = 5;

const UNIT_OPTIONS = [
  { value: "minutes", label: "minutes" },
  { value: "hours", label: "hours" },
];

/** A clock box (`HH:MM`) with its error. */
function TimeField({ draft, set, errors, hint }: SectionProps & { hint?: string }) {
  return (
    <Field id="sched-time" label="Time" hint={hint} error={errors.time}>
      <input
        id="sched-time"
        type="time"
        className={styles.input}
        value={draft.time}
        onChange={(event) => set({ time: event.target.value })}
        {...fieldAria("sched-time", errors.time, Boolean(hint))}
      />
    </Field>
  );
}

/** The seven day boxes, and Weekdays to pick Monday to Friday in one press. */
function DaysField({ draft, set, errors }: SectionProps) {
  const toggle = (key: string, isOn: boolean) =>
    set({ days: WEEKDAY_KEYS.filter((day) => (day === key ? isOn : draft.days.includes(day))) });
  return (
    <Field id="sched-days" label="Days" hint="pick one or more" error={errors.days} isGroup>
      <span className={styles.days}>
        {WEEKDAY_KEYS.map((key, index) => (
          <label key={key} className={styles.check}>
            <input
              type="checkbox"
              checked={draft.days.includes(key)}
              {...fieldAria("sched-days", errors.days, true)}
              onChange={(event) => toggle(key, event.target.checked)}
            />
            {WEEKDAY_LABELS[index]}
          </label>
        ))}
      </span>
      <Button onClick={() => set({ days: WEEKDAY_KEYS.slice(0, WEEKDAYS_COUNT) })}>Weekdays</Button>
    </Field>
  );
}

function EveryFields({
  draft,
  set,
  errors,
  minIntervalMinutes,
  hasStart,
}: SectionProps & { minIntervalMinutes: number; hasStart: boolean }) {
  return (
    <>
      <Field
        id="sched-every"
        label="Every"
        hint={`${minIntervalMinutes} minutes or longer`}
        error={errors.every}
      >
        <input
          id="sched-every"
          type="number"
          min={1}
          className={styles.number}
          value={draft.every}
          onChange={(event) => set({ every: event.target.value })}
          {...fieldAria("sched-every", errors.every, true)}
        />
        <Select
          id="sched-every-unit"
          aria-label="unit"
          className={styles.unit}
          options={UNIT_OPTIONS}
          value={draft.everyUnit}
          onChange={(unit) => set({ everyUnit: unit as FormDraft["everyUnit"] })}
        />
      </Field>
      {hasStart && (
        <Field
          id="sched-start"
          label="Starting"
          hint="empty: counts from when you save"
          error={errors.start}
        >
          <input
            id="sched-start"
            type="datetime-local"
            className={styles.input}
            value={draft.start}
            onChange={(event) => set({ start: event.target.value })}
            {...fieldAria("sched-start", errors.start, true)}
          />
        </Field>
      )}
    </>
  );
}

/** What the schedule fields take besides the section's props. */
export interface ScheduleFieldsProps extends SectionProps {
  /** The scheduler's shortest repeat, for the `Repeat every` hint. */
  minIntervalMinutes: number;
  /** Setup `daily`: a list of times in place of the one Time box. */
  isMultiTime: boolean;
  hasStart: boolean;
  timeHint?: string;
}

/** The fields of the chosen schedule. */
export function ScheduleFields(props: ScheduleFieldsProps) {
  const { draft, set, errors, isMultiTime, timeHint } = props;
  switch (draft.schedule) {
    case "once":
      return (
        <Field id="sched-at" label="Date and time" hint="local time on this PC" error={errors.at}>
          <input
            id="sched-at"
            type="datetime-local"
            className={styles.input}
            value={draft.at}
            onChange={(event) => set({ at: event.target.value })}
            {...fieldAria("sched-at", errors.at, true)}
          />
        </Field>
      );
    case "every":
      return <EveryFields {...props} />;
    case "daily":
      return isMultiTime ? <TimesField {...props} /> : <TimeField {...props} hint={timeHint} />;
    case "weekly":
      return (
        <>
          <DaysField {...props} />
          <TimeField {...props} hint={timeHint} />
        </>
      );
    case "monthly":
      return (
        <>
          <Field
            id="sched-day"
            label="Day of the month"
            hint="31 means the last day in shorter months"
            error={errors.day}
          >
            <input
              id="sched-day"
              type="number"
              min={1}
              max={31}
              className={styles.number}
              value={draft.day}
              onChange={(event) => set({ day: event.target.value })}
              {...fieldAria("sched-day", errors.day, true)}
            />
          </Field>
          <TimeField {...props} hint={timeHint} />
        </>
      );
    case "cron":
      return (
        <Field
          id="sched-cron"
          label="Cron expression"
          hint="5 fields: minute hour day month weekday, such as 0 8 * * 1-5"
          error={errors.cron}
        >
          <input
            id="sched-cron"
            type="text"
            className={`${styles.input} ${styles.wide}`}
            value={draft.cron}
            onChange={(event) => set({ cron: event.target.value })}
            {...fieldAria("sched-cron", errors.cron, true)}
          />
        </Field>
      );
  }
}
