// The New and Edit form (ds7 3), shown in place of the list. One <form> with no native submit:
// Save is a button. It holds the draft, the words the scheduler refused a field with, and the
// status line; the sections are in the order Name, Trigger, Only when, Cooldown, Action, Limits.
// A row's `profile` says which of them its source lets you change; the rest read as words. The
// title is the sheet's h2 (the page sets it through the frame). Nothing here checks a value: the
// scheduler does (live, through the preview, and again on Save) and its words are shown under
// the field they belong to; a preview error waits until its field is touched or Save is pressed.
import { useEffect, useMemo, useRef, useState } from "react";
import type { ScheduleRow, SchedulerView } from "../data/types";
import { ActionSection } from "./ActionSection";
import { Field, fieldAria } from "./Field";
import type { FieldErrors } from "./Field";
import { useMailAccounts, useRoomReads } from "./events";
import type { EventOptions } from "./events";
import { scheduleChoices } from "./events/model";
import type { Choice } from "./events/model";
import { FormFoot } from "./FormFoot";
import { LimitsSection } from "./LimitsSection";
import { usePreview } from "./hooks/usePreview";
import { useSave } from "./hooks/useSave";
import { useTestRun } from "./hooks/useTestRun";
import { newDraft } from "./model/draft";
import type { FormDraft } from "./model/draft";
import { shownPreviewErrors, splitErrors } from "./model/errorFields";
import { isDirty, itemOf, triggerOf } from "./model/toItem";
import type { FormMode } from "./model/toItem";
import { CooldownSection, OnlyWhenSection } from "./RulesSections";
import { draftForRow, LockedNote, LockedSection, OptionFields, SCHEDULER_PROFILE } from "./sources";
import type { FormProfile } from "./sources";
import { TriggerSection } from "./TriggerSection";
import styles from "./form.module.css";

interface ScheduleFormProps {
  mode: FormMode;
  /** The row being edited (Edit only). */
  row?: ScheduleRow;
  /** What this row's source lets the form change; the scheduler's own (no locks) when omitted. */
  profile?: FormProfile;
  view: SchedulerView;
  /** The managers and set-up tools the event selects offer (the page builds them from the store). */
  choices?: { agents: Choice[]; tools: Choice[] };
  onClose: () => void;
  /** The saved row's list key (null if the scheduler didn't say) and the status words to show. */
  onSaved: (rowKey: string | null, words: string) => void;
}

/** Fields whose refusal words go away when the person edits them (`betweenTo` shares one slot). */
const ERROR_SLOT: Partial<Record<keyof FormDraft, keyof FormDraft>> = { betweenTo: "betweenFrom" };

const NO_CHOICES = { agents: [], tools: [] };
/** The first control a person can use: not disabled, and not one of the Time / Event radios. */
const FIRST_CONTROL =
  "input:not(:disabled):not([type=radio]), select:not(:disabled), textarea:not(:disabled)";

/** The form for a new schedule, or for `row`. */
export function ScheduleForm({
  mode,
  row,
  profile = SCHEDULER_PROFILE,
  view,
  choices = NO_CHOICES,
  onClose,
  onSaved,
}: ScheduleFormProps) {
  const initial = useMemo(
    () => (mode === "edit" && row ? draftForRow(row) : null) ?? newDraft(),
    [mode, row],
  );
  const [draft, setDraft] = useState<FormDraft>(initial);
  const [touched, setTouched] = useState<ReadonlySet<string>>(new Set());
  const formRef = useRef<HTMLFormElement>(null);
  // Opening the form moves focus into it (the opener button is gone with the list).
  useEffect(() => {
    formRef.current?.querySelector<HTMLElement>(FIRST_CONTROL)?.focus();
  }, []);
  const preview = usePreview(triggerOf(draft), profile.previewReason === undefined);
  const saving = useSave({ row, mode, draft, initial, preview, onSaved });
  const test = useTestRun({ onWords: saving.setStatus, onRefused: saving.setRefused });
  const isChanged = isDirty(draft, initial);
  const errors: FieldErrors = {
    ...shownPreviewErrors(splitErrors(preview.errors).byField, touched, saving.hasPressed),
    ...saving.refused,
  };
  const writesOff = view.check.ok ? undefined : view.check.words;

  const set = (patch: Partial<FormDraft>) => {
    const keys = Object.keys(patch) as Array<keyof FormDraft>;
    setDraft((current) => ({ ...current, ...patch }));
    setTouched((current) => new Set([...current, ...keys.map((key) => ERROR_SLOT[key] ?? key)]));
    const next = { ...saving.refused };
    for (const key of keys) delete next[ERROR_SLOT[key] ?? key];
    saving.setRefused(next);
  };

  // The accounts are read once, the first time the mail kind is shown.
  const accounts = useMailAccounts(draft.triggerMode === "event" && draft.eventKind === "mail");
  const rooms = useRoomReads(
    draft.triggerMode === "event" && draft.eventKind === "room_message",
    draft.room,
  );
  const eventOptions: EventOptions = {
    accounts,
    rooms,
    ...choices,
    schedules: scheduleChoices(view.rows, row?.itemId ?? null),
    commands: view.commands,
    isApproved: view.approval.state === "approved",
    caps: view.caps,
  };
  const section = { draft, set, errors };
  const { locks } = profile;
  // A tool's or setup's write doesn't go through the scheduler, so its health check doesn't gate it.
  const isTool = profile.source === "tool" || profile.source === "setup";
  return (
    <form ref={formRef} className={styles.form} onSubmit={(event) => event.preventDefault()}>
      {isChanged && (
        <div className={styles.heading}>
          <span className={styles.quiet}>unsaved changes</span>
        </div>
      )}
      <Field
        id="sched-name"
        label={profile.nameLabel}
        hint={locks.name ? undefined : profile.nameHint}
        error={errors.name}
      >
        <input
          id="sched-name"
          type="text"
          className={`${styles.input} ${styles.wide}`}
          value={draft.name}
          disabled={locks.name !== undefined}
          onChange={(event) => set({ name: event.target.value })}
          {...fieldAria("sched-name", errors.name, true)}
        />
        {locks.name && <LockedNote id="sched-name-locked" words={locks.name} />}
      </Field>
      <TriggerSection
        {...section}
        profile={profile}
        preview={preview}
        minIntervalMinutes={view.caps.minIntervalMinutes}
        eventOptions={eventOptions}
      />
      <OnlyWhenSection {...section} lockedReason={locks.onlyWhen} />
      <CooldownSection {...section} lockedReason={locks.cooldown} />
      {profile.options.length > 0 ? (
        <LockedSection id="sched-action-box" legend="Action">
          <OptionFields {...section} options={profile.options} />
        </LockedSection>
      ) : (
        <ActionSection {...section} view={view} lockedReason={locks.action} />
      )}
      <LimitsSection
        {...section}
        globalRunsPerHour={view.caps.globalRunsPerHour}
        lockedReason={locks.limits}
      />
      <FormFoot
        mode={mode}
        isDirty={isChanged}
        writesOff={isTool ? undefined : writesOff}
        isSaving={saving.isSaving}
        isTesting={test.isRunning}
        status={saving.status}
        testReason={profile.testReason}
        onSave={() => void saving.save()}
        onTest={() => {
          saving.markPressed();
          void test.start(itemOf(draft, "new"));
        }}
        onCancel={onClose}
      />
    </form>
  );
}
