// The fields of the event kinds that watch Signal itself (ds7 3.2): an agent finishing or
// needing approval, usage near its limit, a tool going down, and another schedule finishing
// (a chain). `SignalFields` picks by the draft's `eventKind`.
import type { SectionProps } from "../Field";
import { ChoiceField, TextField } from "./Inputs";
import type { EventOptions } from "./EventSection";

const toOptions = (choices: ReadonlyArray<{ id: string; name: string }>) =>
  choices.map(({ id, name }) => ({ value: id, label: name }));

/** The fields of the chosen inside kind, or nothing for an outside one. */
export function SignalFields(props: SectionProps & { options: EventOptions }) {
  const { options } = props;
  switch (props.draft.eventKind) {
    case "agent_finished":
    case "agent_approval":
      return (
        <ChoiceField
          {...props}
          id="sched-agent"
          label="Agent"
          field="agent"
          options={[
            { value: "any_manager", label: "any manager" },
            { value: "main", label: "Main" },
            ...toOptions(options.agents),
          ]}
        />
      );
    case "usage_near_limit":
      return (
        <>
          <ChoiceField
            {...props}
            id="sched-usage-window"
            label="Window"
            field="usageWindow"
            options={[
              { value: "five_hour", label: "5-hour" },
              { value: "weekly", label: "weekly" },
              { value: "either", label: "either" },
            ]}
          />
          <TextField
            {...props}
            id="sched-usage-pct"
            label="At"
            field="usagePct"
            isNumber
            min={1}
            max={100}
            suffix="%"
            hint={`empty: the usage guard's limits (5-hour ${options.caps.fiveHourPct}%, weekly ${options.caps.weeklyPct}%)`}
          />
        </>
      );
    case "tool_down":
      return (
        <ChoiceField
          {...props}
          id="sched-down-tool"
          label="Tool"
          field="downTool"
          options={[{ value: "any", label: "any tool" }, ...toOptions(options.tools)]}
        />
      );
    case "item_done":
      return (
        <>
          <ChoiceField
            {...props}
            id="sched-chain-item"
            label="Schedule"
            field="chainItem"
            empty="Choose a schedule"
            options={toOptions(options.schedules)}
            hint={options.schedules.length === 0 ? "No other schedules yet." : undefined}
          />
          <ChoiceField
            {...props}
            id="sched-chain-when"
            label="When it"
            field="chainWhen"
            options={[
              { value: "finishes", label: "finishes" },
              { value: "fails", label: "fails" },
              { value: "either", label: "finishes or fails" },
            ]}
          />
        </>
      );
    default:
      return null;
  }
}
