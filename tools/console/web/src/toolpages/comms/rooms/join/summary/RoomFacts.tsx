// The room's facts and your join report's ticks (spec 6.2 item 1).
import type { ReactNode } from "react";
import type { Person, ReportTick, RoomSummary } from "../../../../../api/rooms";
import { keyedName, listNames, look, MODE_LINES, MODE_NAMES } from "../../../../../rooms";
import styles from "./summary.module.css";

const TICKS: readonly (readonly [ReportTick, string])[] = [
  ["files", "Files"],
  ["information", "Information"],
  ["scripts", "Your own scripts and tools"],
];

const REPORT_LINE =
  "Signal tools and which are shared, PC specs, Claude plan and headroom, skill and MCP names";

const named = (people: readonly Person[]) => listNames(people.map(keyedName));

export function RoomFacts({ summary }: { summary: RoomSummary }): ReactNode {
  const owners = summary.members.filter((person) => person.role === "owner");
  const managers = summary.members.filter((person) => person.role === "manager");
  const { model, payer, mode } = summary;
  return (
    <dl className={look.facts}>
      <dt>Owner</dt>
      <dd>{owners.length ? named(owners) : "couldn't check"}</dd>
      {managers.length > 0 && (
        <>
          <dt>Managers</dt>
          <dd>{named(managers)}</dd>
        </>
      )}
      <dt>Mode</dt>
      <dd>
        {MODE_NAMES[mode]} · {MODE_LINES[mode]}
      </dd>
      {summary.allows.roomAgent && (
        <>
          <dt>Room agent</dt>
          <dd>{[model, payer.text].filter(Boolean).join(" · ") || "couldn't check"}</dd>
        </>
      )}
      <dt>Your join report</dt>
      <dd>{REPORT_LINE}</dd>
    </dl>
  );
}

export function ReportTicks(props: { ticks: ReportTick[]; onChange(ticks: ReportTick[]): void }) {
  const { ticks, onChange } = props;
  return (
    <fieldset className={`${look.field} ${styles.fields}`}>
      <legend>Also share in your join report</legend>
      {TICKS.map(([tick, label]) => (
        <label key={tick} className={look.check}>
          <input
            type="checkbox"
            checked={ticks.includes(tick)}
            onChange={(event) =>
              onChange(
                event.target.checked ? [...ticks, tick] : ticks.filter((held) => held !== tick),
              )
            }
          />
          {label}
        </label>
      ))}
    </fieldset>
  );
}
