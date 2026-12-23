// The SCREENS list (ds6 spec 3): one row per display the last sleep touched, with the time of
// that sleep in the sub-head. While awake these are still the last sleep's rows, which is what
// the head says. The names and details come from the tool, so they are text only.
import { FactRows } from "../shared/FactRows";
import shared from "../shared/hardware.module.css";
import type { SleepData } from "./parse";
import { formatStamp, screenRows } from "./sleepWords";

/** The list, or nothing when no sleep has touched a display. */
export function ScreensList({ view }: { view: SleepData }) {
  const rows = screenRows(view.screens);
  if (rows.length === 0) return null;
  return (
    <section aria-labelledby="sleepmode-screens-h">
      <div className={shared.subhead}>
        <h3 id="sleepmode-screens-h" className="hud-label">
          Screens
        </h3>
        {view.since && (
          <span className={shared.subheadWords}>at the last sleep · {formatStamp(view.since)}</span>
        )}
      </div>
      <FactRows
        rows={rows.map((row) => ({
          label: row.key,
          tag: row.isProjector ? "projector" : undefined,
          value: row.method,
          detail: row.detail || undefined,
        }))}
      />
    </section>
  );
}
