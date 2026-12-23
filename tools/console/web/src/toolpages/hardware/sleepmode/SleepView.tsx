// The Sleep mode view (ds6 spec 3): the big state, the controls, then SCREENS and RGB LIGHTS
// with the last step's notes as `!` lines. Never used: the state and controls, then the frame's
// empty state. An error or stale read is the frame's (it shows `Not updating`), not drawn here.
import { useMemo } from "react";
import { useTicker } from "../../../time";
import type { ListState } from "../../frame";
import shared from "../shared/hardware.module.css";
import { LightsList } from "./LightsList";
import { parseSleepView } from "./parse";
import { ScreensList } from "./ScreensList";
import { SleepControls } from "./SleepControls";
import { SleepStateBlock } from "./SleepStateBlock";
import { isNeverUsed } from "./sleepWords";
import styles from "./sleepmode.module.css";

// The relative `in 8 h 20 m` is by the minute; the poll re-renders every 10 s anyway.
const TICK_MS = 30_000;

/** The sheet's content. */
export function SleepView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseSleepView(data), [data]);
  const now = useTicker(TICK_MS);
  if (!view) return state.empty;
  const notes = [...(view.lights.configError ? [view.lights.configError] : []), ...view.notes];
  return (
    <div className={styles.view}>
      <SleepStateBlock view={view} now={now} />
      <SleepControls isAsleep={view.isAsleep} />
      {isNeverUsed(view) ? (
        state.empty
      ) : (
        <>
          <ScreensList view={view} />
          <LightsList view={view} />
          {notes.map((note, index) => (
            <p key={index} className={shared.warn}>
              ! {note}
            </p>
          ))}
        </>
      )}
    </div>
  );
}
