// The title row's usage readout (ds1 3.2), right-aligned: `Claude usage ·
// 5-hour 42% ▬ · resets 14:10 · week 18% ▬`, the numbers bold and a meter
// after each that only repeats the number; or `Usage off` / `Usage not read
// yet` in words. The full sentence is the tooltip. Under 720px the long words
// drop (`5-hour 42% · week 18%`); the tooltip keeps them. Its data is the
// `tasks` event's usage (tools/usage through signal_tasks.read_usage), the
// switch rows and the windows ticked in Advanced.
import { Fragment } from "react";
import { DEFAULT_UI_PREFS } from "../../api";
import { useStore } from "../../state";
import styles from "./header.module.css";
import { usageView } from "./usageWords";
import type { WindowPart } from "./usageWords";

/** One window: its label, its bold percent and the meter, then the reset (long words only). */
function WindowWords({ part }: { part: WindowPart }) {
  return (
    <>
      {part.label} <b>{part.pct === null ? "--" : `${part.pct}%`}</b>
      {part.pct !== null && (
        <span className={styles.meter} aria-hidden="true">
          <i style={{ width: `${Math.min(100, part.pct)}%` }} />
        </span>
      )}
      {part.resets && <span className={styles.long}> · resets {part.resets}</span>}
    </>
  );
}

/** The readout for the current store, re-read at `now` (epoch ms). */
export function UsageReadout({ now }: { now: number }) {
  const { state } = useStore();
  const view = usageView({
    usage: state.tasks?.usage ?? null,
    rows: state.toolSwitches,
    shown: (state.uiPrefs ?? DEFAULT_UI_PREFS).usageWindows,
    now,
  });
  if (view.kind === "hidden") return null;
  if (view.kind === "words") {
    return (
      <span className={styles.usage} title={view.title}>
        <b>{view.text}</b>
      </span>
    );
  }
  return (
    <span className={styles.usage} title={view.title}>
      <span className={styles.long}>Claude usage · </span>
      {view.windows.map((part, index) => (
        <Fragment key={part.name}>
          {index > 0 && " · "}
          <WindowWords part={part} />
        </Fragment>
      ))}
    </span>
  );
}
