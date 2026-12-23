// The Event half of the Trigger section (ds7 3.2): the Event select in two groups, the fields of
// the chosen kind, and `How it's checked`. Everything it needs from outside the form (accounts,
// rooms, agents, tools, the other schedules, the allowed commands) comes in as `options`, so it
// never reads the store.
import type { Caps } from "../../data/types";
import type { SectionProps } from "../Field";
import type { PreviewState } from "../hooks/usePreview";
import { HowChecked } from "./HowChecked";
import { ChoiceField } from "./Inputs";
import { OutsideFields } from "./OutsideFields";
import { RoomFields } from "./rooms";
import type { RoomReads } from "./rooms";
import { SignalFields } from "./SignalFields";
import type { MailAccountsRead } from "./useMailAccounts";
import { EVENT_KINDS } from "./model";
import type { Choice } from "./model";

/** What the event fields offer that the draft can't hold. */
export interface EventOptions {
  accounts: MailAccountsRead;
  rooms: RoomReads;
  agents: Choice[];
  tools: Choice[];
  schedules: Choice[];
  commands: Readonly<Record<string, readonly string[]>>;
  isApproved: boolean;
  caps: Caps;
}

const GROUPS = ["Outside Signal", "Inside Signal"] as const;

/** The Event select, the chosen kind's fields and How it's checked. */
export function EventSection(
  props: SectionProps & { preview: PreviewState; options: EventOptions },
) {
  const { draft, set, errors, preview, options } = props;
  const section = { draft, set, errors, options };
  return (
    <>
      <ChoiceField
        {...section}
        id="sched-event"
        label="Event"
        field="eventKind"
        options={GROUPS.flatMap((group) =>
          EVENT_KINDS.filter((info) => info.group === group).map((info) => ({
            value: info.kind,
            label: info.label,
            group,
          })),
        )}
      />
      <OutsideFields {...section} />
      <RoomFields {...section} />
      <SignalFields {...section} />
      <HowChecked
        draft={draft}
        set={set}
        errors={errors}
        preview={preview}
        minIntervalMinutes={options.caps.minIntervalMinutes}
      />
    </>
  );
}
