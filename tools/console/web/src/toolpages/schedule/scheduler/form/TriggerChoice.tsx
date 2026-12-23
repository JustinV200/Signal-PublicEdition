// The Time / Event choice at the top of the Trigger section (ds7 3.2): two bordered options, a
// native radio each, with an accent edge on the chosen one so it holds in High contrast.
import type { TriggerMode } from "./model/draft";
import styles from "./form.module.css";

const CHOICES: ReadonlyArray<{ mode: TriggerMode; name: string; hint: string }> = [
  { mode: "time", name: "Time", hint: "at a time, or on a repeat" },
  { mode: "event", name: "Event", hint: "when something happens" },
];

const EVENT_OFF_WORDS = "not for this schedule: it runs by time only";

/** The two trigger options; `onChange` gets the picked mode. */
export function TriggerChoice({
  mode,
  isEventOn = true,
  onChange,
}: {
  mode: TriggerMode;
  /** False: the Event option is off (a tool's or setup's schedule runs by time only). */
  isEventOn?: boolean;
  onChange: (mode: TriggerMode) => void;
}) {
  return (
    <div className={styles.options}>
      {CHOICES.map((choice) => (
        <label
          key={choice.mode}
          className={`${styles.option} ${mode === choice.mode ? styles.chosen : ""}`}
        >
          <input
            type="radio"
            name="sched-trigger"
            checked={mode === choice.mode}
            disabled={choice.mode === "event" && !isEventOn}
            onChange={() => onChange(choice.mode)}
          />
          <span>
            <strong>{choice.name}</strong>
            <span className={styles.hint}>
              {choice.mode === "event" && !isEventOn ? EVENT_OFF_WORDS : choice.hint}
            </span>
          </span>
        </label>
      ))}
    </div>
  );
}
