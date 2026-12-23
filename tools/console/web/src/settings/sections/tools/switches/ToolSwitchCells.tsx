// One Tools row's switches and what they said (ds1 5.1): Active and Show tab, each a
// label and a Switch with On / Off in words, then under the row either the question
// before turning off a tool others need, or the note the last flip left. A tool with no
// switch says so in words instead (sessions has no Active, contextmeter no Show tab).
import type { ReactNode } from "react";
import type { ToolHealth } from "../../../../api";
import { Button, Switch } from "../../../../ui";
import { sectionStyles } from "../../../../settingskit";
import styles from "./switches.module.css";
import { offQuestion, turnOffAllLabel } from "./switchWords";
import type { ToolSwitches } from "./useToolSwitches";

const SWITCHING = "switching…";
const ACTIVE_FIRST = "turn Active on first";
const ACTIVE_TITLE =
  "Active starts or stops the tool: its processes, server, hooks and timers. Settings and data stay.";
const SHOW_TAB_TITLE =
  "Show tab only hides or shows its tab. A hidden tool's page opens from this row.";

/** The words in place of a switch the tool doesn't have. */
function missingWords(tool: string, which: "active" | "showTab"): string {
  if (which === "active") return "always on: it runs main and the managers";
  return tool === "contextmeter" ? "no page: ctx % is in the agent tree" : "no page";
}

function Labelled({
  label,
  title,
  children,
}: {
  label: string;
  title?: string;
  children: ReactNode;
}) {
  return (
    <span className={styles.switchCell}>
      <span className={styles.switchLabel} title={title}>
        {label}
      </span>
      {children}
    </span>
  );
}

/** The row's Active and Show tab switches; nothing for a tool that isn't set up or has no row yet. */
export function ToolSwitchCells({ row, sw }: { row: ToolHealth; sw: ToolSwitches }) {
  const switchRow = sw.rows.get(row.id);
  if (row.state === "not_set_up" || !switchRow) return null;
  const isPending = sw.pending[row.id] === true;
  const busy = isPending ? SWITCHING : undefined;
  const asked = sw.optimistic[row.id];
  // What the switches show: the flip's asked state while it is out, else the server's.
  const isActive = asked?.active ?? row.active;
  const isShown = asked?.showTab ?? switchRow.showTab;
  const has = (name: "active" | "showTab") => switchRow.switches.includes(name);
  return (
    <>
      <Labelled label="Active" title={ACTIVE_TITLE}>
        {has("active") ? (
          <Switch
            label={`${row.name}: Active`}
            // The row's own Active, from setup status: a Down tool reads On if it is.
            isOn={isActive}
            onChange={(isOn) => sw.setActive(row.id, isOn)}
            disabledReason={busy}
          />
        ) : (
          <span className={sectionStyles.meta}>{missingWords(row.id, "active")}</span>
        )}
      </Labelled>
      <Labelled label="Show tab" title={SHOW_TAB_TITLE}>
        {has("showTab") ? (
          <Switch
            label={`${row.name}: Show tab`}
            // With Active off there is no tab, so it reads Off; the saved choice comes back with Active.
            isOn={isActive && isShown}
            onChange={(isOn) => sw.setShowTab(row.id, isOn)}
            disabledReason={isActive ? busy : ACTIVE_FIRST}
          />
        ) : (
          <span className={sectionStyles.meta}>{missingWords(row.id, "showTab")}</span>
        )}
      </Labelled>
      {isPending && (
        <span className={sectionStyles.meta} role="status">
          {SWITCHING}
        </span>
      )}
    </>
  );
}

/** Under the row: the turn-off question when it is this tool's, else the last flip's note. */
export function ToolSwitchNote({ row, sw }: { row: ToolHealth; sw: ToolSwitches }) {
  const asked = sw.question?.tool === row.id ? sw.question : null;
  if (asked) {
    return (
      <div className={styles.switchNote} role="group" aria-label={`Turn ${row.name} off?`}>
        <span>{offQuestion(row.name, asked.dependents, sw.names)}</span>
        <Button onClick={() => sw.answer(true)}>{turnOffAllLabel(asked.dependents.length)}</Button>
        <Button onClick={() => sw.answer(false)}>Keep {row.name} on</Button>
      </div>
    );
  }
  const note = sw.notes[row.id];
  return note ? (
    <p className={styles.switchNote} role="status">
      {note}
    </p>
  ) : null;
}
