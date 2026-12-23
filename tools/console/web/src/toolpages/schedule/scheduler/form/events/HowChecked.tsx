// `How it's checked` (ds7 3.2, 5): the `Check every` box for a polled kind, then the line the
// scheduler's preview gave (or, before it answers, the line the kind implies, so the heading is
// never empty), the chain's loop note, and the note that repeats of one event count once.
import { Field, fieldAria } from "../Field";
import type { SectionProps } from "../Field";
import type { PreviewState } from "../hooks/usePreview";
import type { FormDraft } from "../model/draft";
import { DEFAULT_EVERY_MINUTES, kindOf } from "./model";
import styles from "../form.module.css";

const SUBSCRIBED_WORDS =
  "Arrives as it happens: the sessions daemon tells the scheduler the moment it does.";
const CHAIN_WORDS =
  "Arrives as it happens: the scheduler sees the moment that schedule's run ends.";
const LOOP_NOTE =
  "A chain that loops back here is refused at Save, and a running chain stops after 5 links.";
const ROOM_BATCH_NOTE =
  "It runs at most once each check. Messages that arrived since the last check come together, the newest 20 of them.";
const ONCE_NOTE =
  "Repeated copies of the same event (the same mail, the same PR state) count once.";

/** The line under the Check every box: the preview's `checked` once it's ok, else from the kind. */
function checkedWords(draft: FormDraft, preview: PreviewState, emptyMinutes: number): string {
  const { checked } = preview;
  const isChain = draft.eventKind === "item_done";
  const subscribed = isChain ? CHAIN_WORDS : SUBSCRIBED_WORDS;
  if (preview.status === "ok" && checked) {
    return checked.method === "subscribe" ? subscribed : polledWords(checked.minutes);
  }
  // No answer yet (or none for these fields): the kind alone says how it is watched.
  if (!kindOf(draft.eventKind).isPolled) return subscribed;
  return polledWords(Number(draft.everyMinutes) || emptyMinutes);
}

/** `Checked every 10 minutes: ...`. */
function polledWords(minutes: number): string {
  const unit = `${minutes} minute${minutes === 1 ? "" : "s"}`;
  return `Checked every ${unit}: the scheduler asks for new matches on that beat.`;
}

/** The How it's checked block. */
export function HowChecked({
  draft,
  set,
  errors,
  preview,
  minIntervalMinutes,
}: SectionProps & { preview: PreviewState; minIntervalMinutes: number }) {
  const isChain = draft.eventKind === "item_done";
  // An empty box means the scheduler's default, unless the configured minimum is higher.
  const emptyMinutes = Math.max(DEFAULT_EVERY_MINUTES, minIntervalMinutes);
  const words = checkedWords(draft, preview, emptyMinutes);
  return (
    <>
      <h3 className={styles.legend}>How it&apos;s checked</h3>
      {kindOf(draft.eventKind).isPolled && (
        <Field
          id="sched-every-minutes"
          label="Check every"
          hint={`${minIntervalMinutes} minutes or more; empty: ${emptyMinutes}`}
          error={errors.everyMinutes}
        >
          <input
            id="sched-every-minutes"
            type="number"
            min={minIntervalMinutes}
            className={styles.number}
            value={draft.everyMinutes}
            onChange={(event) => set({ everyMinutes: event.target.value })}
            {...fieldAria("sched-every-minutes", errors.everyMinutes, true)}
          />
          <span className={styles.quiet}>minutes</span>
        </Field>
      )}
      <p>{words}</p>
      {draft.eventKind === "room_message" && <p className={styles.hint}>{ROOM_BATCH_NOTE}</p>}
      {isChain && <p className={styles.hint}>{LOOP_NOTE}</p>}
      <p className={styles.hint}>{ONCE_NOTE}</p>
    </>
  );
}
