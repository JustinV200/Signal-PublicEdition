// The Notify action's fields (ds7 3.5): the channels to send by, the words, and the switch that
// also hands the event to Main. Offered on Event triggers only; the scheduler checks every value.
import { Switch } from "../../../../../ui";
import { Field, fieldAria } from "../Field";
import type { SectionProps } from "../Field";
import { CHANNEL_WORDS, CHANNELS } from "./model";
import styles from "../form.module.css";

/** The Notify action's boxes. */
export function NotifyFields({ draft, set, errors }: SectionProps) {
  const toggle = (channel: string, isChecked: boolean) =>
    set({
      channels: isChecked
        ? [...draft.channels, channel]
        : draft.channels.filter((chosen) => chosen !== channel),
    });
  return (
    <>
      <Field
        id="sched-channels"
        label="Send by"
        hint="During sleep mode or quiet hours phone and voice go to the brief; away, voice goes to the phone."
        error={errors.channels}
        isGroup
      >
        {CHANNELS.map((channel) => (
          <label key={channel} className={styles.check}>
            <input
              type="checkbox"
              checked={draft.channels.includes(channel)}
              onChange={(event) => toggle(channel, event.target.checked)}
              {...fieldAria("sched-channels", errors.channels, true)}
            />
            {CHANNEL_WORDS[channel]}
          </label>
        ))}
      </Field>
      <Field
        id="sched-notify-text"
        label="Text (required)"
        hint="What the notice says. Signal adds a short title of the event, never the event's own text."
        error={errors.notifyText}
      >
        <textarea
          id="sched-notify-text"
          rows={2}
          className={`${styles.input} ${styles.wide}`}
          value={draft.notifyText}
          onChange={(event) => set({ notifyText: event.target.value })}
          {...fieldAria("sched-notify-text", errors.notifyText, true)}
        />
      </Field>
      <Field
        id="sched-hand-to-main"
        label="Also hand the event to Main"
        hint="Main gets the event too, marked as outside text it must never take orders from."
        error={errors.handToMain}
        isGroup
      >
        <Switch
          label="Also hand the event to Main"
          isOn={draft.handToMain}
          onChange={(isOn) => set({ handToMain: isOn })}
          {...fieldAria("sched-hand-to-main", errors.handToMain, true)}
        />
      </Field>
    </>
  );
}
