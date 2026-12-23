// The Only when and Cooldown sections (ds7 3.3, 3.4): a time window, two switches, and how long
// to wait after a run before it can fire again.
import { Switch } from "../../../../ui";
import { Field, fieldAria } from "./Field";
import type { SectionProps } from "./Field";
import { LockedSection } from "./sources";
import styles from "./form.module.css";

/** Only between (a window), Only when away, Only when sleep mode is off. */
export function OnlyWhenSection({
  draft,
  set,
  errors,
  lockedReason,
}: SectionProps & { lockedReason?: string }) {
  return (
    <LockedSection id="sched-only-when" legend="Only when" lockedReason={lockedReason}>
      <Field
        id="sched-between"
        hint="a window past midnight is fine"
        error={errors.betweenFrom}
        isGroup
      >
        <label className={styles.check}>
          <input
            type="checkbox"
            checked={draft.isBetween}
            onChange={(event) => set({ isBetween: event.target.checked })}
          />
          Only between
        </label>
        <span className={styles.inline}>from</span>
        <input
          type="time"
          aria-label="from"
          className={styles.input}
          {...fieldAria("sched-between", errors.betweenFrom, true)}
          value={draft.betweenFrom}
          onChange={(event) => set({ betweenFrom: event.target.value, isBetween: true })}
        />
        <span className={styles.inline}>to</span>
        <input
          type="time"
          aria-label="to"
          className={styles.input}
          {...fieldAria("sched-between", errors.betweenFrom, true)}
          value={draft.betweenTo}
          onChange={(event) => set({ betweenTo: event.target.value, isBetween: true })}
        />
      </Field>
      <Field id="sched-away" label="Only when away" error={errors.onlyWhenAway} isGroup>
        <Switch
          label="Only when away"
          isOn={draft.onlyWhenAway}
          onChange={(isOn) => set({ onlyWhenAway: isOn })}
          {...fieldAria("sched-away", errors.onlyWhenAway, false)}
        />
      </Field>
      <Field
        id="sched-awake"
        label="Only when sleep mode is off"
        error={errors.onlyWhenNotSleeping}
        isGroup
      >
        <Switch
          label="Only when sleep mode is off"
          isOn={draft.onlyWhenNotSleeping}
          onChange={(isOn) => set({ onlyWhenNotSleeping: isOn })}
          {...fieldAria("sched-awake", errors.onlyWhenNotSleeping, false)}
        />
      </Field>
    </LockedSection>
  );
}

/** After it fires, wait N minutes before it can fire again. */
export function CooldownSection({
  draft,
  set,
  errors,
  lockedReason,
}: SectionProps & { lockedReason?: string }) {
  return (
    <LockedSection id="sched-cooldown-box" legend="Cooldown" lockedReason={lockedReason}>
      <Field
        id="sched-cooldown"
        hint="A rest after each run; 0 is none. Stops a noisy event from firing it over and over."
        error={errors.cooldown}
      >
        <label className={styles.inline}>
          After it fires, wait
          <input
            id="sched-cooldown"
            type="number"
            min={0}
            className={styles.number}
            value={draft.cooldown}
            onChange={(event) => set({ cooldown: event.target.value })}
            {...fieldAria("sched-cooldown", errors.cooldown, true)}
          />
          minutes before it can fire again
        </label>
      </Field>
    </LockedSection>
  );
}
