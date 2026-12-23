// The Trigger section (ds7 3.2): the Time / Event option boxes, then either the Schedule select
// and the fields the chosen schedule takes, or the Event section, then the live preview. A
// source's profile narrows it: the Event choice may be off, the select may offer one kind, a
// list of times may replace the Time box, and the preview may give way to words. Locked (an
// event wait's trigger), it shows its fields disabled under the lock's words.
import type { SectionProps } from "./Field";
import { ChoiceField, EventSection } from "./events";
import type { EventOptions } from "./events";
import { LockedNote, LockedSection, SCHEDULER_PROFILE } from "./sources";
import type { FormProfile } from "./sources";
import { PreviewPanel } from "./PreviewPanel";
import type { PreviewState } from "./hooks/usePreview";
import { ScheduleFields } from "./time";
import { TriggerChoice } from "./TriggerChoice";
import { withTriggerMode } from "./model/draft";
import type { ScheduleKind } from "./model/draft";

const SCHEDULE_OPTIONS: ReadonlyArray<{ value: ScheduleKind; word: string }> = [
  { value: "once", word: "Once" },
  { value: "every", word: "Repeat every" },
  { value: "daily", word: "Daily" },
  { value: "weekly", word: "Weekly" },
  { value: "monthly", word: "Monthly" },
  { value: "cron", word: "Cron" },
];

interface TriggerSectionProps extends SectionProps {
  preview: PreviewState;
  /** The scheduler's shortest repeat, for the `Repeat every` hint. */
  minIntervalMinutes: number;
  /** The lists the Event fields offer (accounts, agents, tools, other schedules). */
  eventOptions: EventOptions;
  /** What this source lets the form change; the scheduler's own when omitted. */
  profile?: FormProfile;
}

/** The Trigger section. */
export function TriggerSection({
  preview,
  minIntervalMinutes,
  eventOptions,
  profile = SCHEDULER_PROFILE,
  ...section
}: TriggerSectionProps) {
  const { draft, set } = section;
  const offered = SCHEDULE_OPTIONS.filter(
    ({ value }) => profile.schedules === null || profile.schedules.includes(value),
  );
  const isLocked = profile.locks.trigger !== undefined;
  return (
    <LockedSection
      id="sched-trigger"
      legend="Trigger"
      lockedReason={profile.locks.trigger}
      keepFields
    >
      <TriggerChoice
        mode={draft.triggerMode}
        isEventOn={profile.allowsEvent}
        onChange={(mode) => set(withTriggerMode(draft, mode))}
      />
      {draft.triggerMode === "event" ? (
        <EventSection {...section} preview={preview} options={eventOptions} />
      ) : (
        <>
          <ChoiceField
            {...section}
            id="sched-schedule"
            label="Schedule"
            field="schedule"
            hint={profile.scheduleReason}
            disabledReason={offered.length === 1 ? "Only one schedule fits this item." : undefined}
            options={offered.map(({ value, word }) => ({ value, label: word }))}
          />
          <ScheduleFields
            {...section}
            minIntervalMinutes={minIntervalMinutes}
            isMultiTime={profile.isMultiTime}
            hasStart={profile.hasStart}
            timeHint={profile.timeHint}
          />
        </>
      )}
      {profile.previewReason ? (
        !isLocked && <LockedNote id="sched-preview-words" words={profile.previewReason} />
      ) : (
        <PreviewPanel preview={preview} />
      )}
    </LockedSection>
  );
}
