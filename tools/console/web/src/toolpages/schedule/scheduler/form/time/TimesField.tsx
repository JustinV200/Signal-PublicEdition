// A setup task's list of times (u13b plan 3): one time box per time, labelled `Time 1`, `Time 2`,
// `Add a time` up to six, and a Remove button per box while more than one is left.
import { Button } from "../../../../../ui";
import { Field, fieldAria } from "../Field";
import type { SectionProps } from "../Field";
import styles from "../form.module.css";

/** The most times one task takes (setup's own cap). */
export const MAX_TIMES = 6;

/** The times list. */
export function TimesField({ draft, set, errors }: SectionProps) {
  const times = draft.times;
  const change = (next: string[]) => set({ times: next });
  return (
    <Field id="sched-times" label="Times" hint={`up to ${MAX_TIMES}`} error={errors.time} isGroup>
      {times.map((time, index) => (
        <span key={index} className={styles.timeRow}>
          <label className={styles.inline}>
            {`Time ${index + 1}`}
            <input
              type="time"
              className={styles.input}
              value={time}
              onChange={(event) =>
                change(times.map((old, at) => (at === index ? event.target.value : old)))
              }
              {...fieldAria("sched-times", errors.time, true)}
            />
          </label>
          {times.length > 1 && (
            <Button onClick={() => change(times.filter((_, at) => at !== index))}>
              Remove<span className="sr-only">{` time ${index + 1}`}</span>
            </Button>
          )}
        </span>
      ))}
      {times.length < MAX_TIMES && (
        <Button onClick={() => change([...times, ""])}>Add a time</Button>
      )}
    </Field>
  );
}
