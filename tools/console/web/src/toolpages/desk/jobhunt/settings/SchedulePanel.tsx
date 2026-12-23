// The schedule part of the run settings form: at set times (a time input each, Add a time) or
// every few hours (a Select and a first and last run), and the days as seven toggle buttons.
// Times and days are only ever picked, never typed as text. Nothing here saves; the form's
// Save does.
import { Button, Mark, Select } from "../../../../ui";
import type { SelectOption } from "../../../../ui";
import { addTime, freeTime, removeTime, setTime, toggleDay } from "./draft";
import type { Draft } from "./draft";
import type { Limits, ScheduleMode } from "./parseRunSettings";
import styles from "./settings.module.css";

const DAY_NAMES: Record<string, string> = {
  mon: "Mon",
  tue: "Tue",
  wed: "Wed",
  thu: "Thu",
  fri: "Fri",
  sat: "Sat",
  sun: "Sun",
};
const MODES: readonly { value: ScheduleMode; label: string }[] = [
  { value: "times", label: "At set times" },
  { value: "every", label: "Every few hours" },
];
const QUARTER_HOUR_S = 900;

interface SchedulePanelProps {
  draft: Draft;
  limits: Limits;
  onChange: (draft: Draft) => void;
}

function hourOptions(limits: Limits): SelectOption[] {
  return limits.everyHours.map((hours) => ({ value: String(hours), label: `${hours} hours` }));
}

function TimesList({ draft, limits, onChange }: SchedulePanelProps) {
  const { times } = draft.schedule;
  const isFull = times.length >= limits.maxTimes;
  return (
    <div className={styles.group}>
      <ul className={styles.timeList}>
        {times.map((at, index) => (
          <li key={index} className={styles.timeRow}>
            <input
              type="time"
              step={QUARTER_HOUR_S}
              className={styles.input}
              aria-label={`Run time ${index + 1}`}
              value={at}
              onChange={(event) => onChange(setTime(draft, index, event.target.value))}
            />
            <Button
              disabledReason={times.length <= 1 ? "at least one time" : undefined}
              title={`Remove ${at}`}
              onClick={() => onChange(removeTime(draft, index))}
            >
              Remove
            </Button>
          </li>
        ))}
      </ul>
      <div className={styles.addRow}>
        <Button
          disabledReason={isFull ? `up to ${limits.maxTimes} times` : undefined}
          onClick={() => onChange(addTime(draft, freeTime(times), limits.maxTimes))}
        >
          Add a time
        </Button>
      </div>
    </div>
  );
}

function EveryFields({ draft, limits, onChange }: SchedulePanelProps) {
  const { schedule } = draft;
  const edit = (change: Partial<typeof schedule>) =>
    onChange({ ...draft, schedule: { ...schedule, ...change } });
  return (
    <div className={styles.everyRow}>
      <label htmlFor="jh-every-hours">Hours between runs</label>
      <Select
        id="jh-every-hours"
        options={hourOptions(limits)}
        value={String(schedule.everyHours)}
        onChange={(value) => edit({ everyHours: Number(value) })}
      />
      <label htmlFor="jh-every-start">First run</label>
      <input
        id="jh-every-start"
        type="time"
        step={QUARTER_HOUR_S}
        className={styles.input}
        value={schedule.start}
        onChange={(event) => edit({ start: event.target.value })}
      />
      <label htmlFor="jh-every-end">Last run</label>
      <input
        id="jh-every-end"
        type="time"
        step={QUARTER_HOUR_S}
        className={styles.input}
        value={schedule.end}
        onChange={(event) => edit({ end: event.target.value })}
      />
    </div>
  );
}

function Days({ draft, limits, onChange }: SchedulePanelProps) {
  const { days } = draft.schedule;
  return (
    <div className={styles.group}>
      <h4 className={styles.groupHead}>Days</h4>
      <div className={styles.dayRow} role="group" aria-label="Days of the week">
        {limits.days.map((day) => {
          const isOn = days.includes(day);
          const isLast = isOn && days.length === 1;
          return (
            <button
              key={day}
              type="button"
              className={styles.day}
              aria-pressed={isOn}
              disabled={isLast}
              title={isLast ? "at least one day" : undefined}
              onClick={() => onChange(toggleDay(draft, day, limits.days))}
            >
              {isOn && <Mark shape="check" />} {DAY_NAMES[day] ?? day}
              <span className={styles.dayState}>{isOn ? " on" : " off"}</span>
            </button>
          );
        })}
      </div>
      {days.length === 1 && <p className={styles.quiet}>At least one day stays on.</p>}
    </div>
  );
}

/** The mode radios, the times or the every fields, and the days. */
export function SchedulePanel(props: SchedulePanelProps) {
  const { draft, onChange } = props;
  const { mode } = draft.schedule;
  return (
    <fieldset className={styles.fieldset}>
      <legend className={styles.legend}>Schedule</legend>
      <div className={styles.modeRow} role="radiogroup" aria-label="How runs are timed">
        {MODES.map((choice) => (
          <label key={choice.value} className={styles.mode}>
            <input
              type="radio"
              name="jh-mode"
              checked={mode === choice.value}
              onChange={() =>
                onChange({ ...draft, schedule: { ...draft.schedule, mode: choice.value } })
              }
            />
            {choice.label}
          </label>
        ))}
      </div>
      {mode === "times" ? <TimesList {...props} /> : <EveryFields {...props} />}
      <Days {...props} />
    </fieldset>
  );
}
