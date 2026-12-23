// The RGB LIGHTS list (ds6 spec 3): what the lights will do (the Lights setting), whether
// OpenRGB.exe is there, and what the last sleep and wake did. A `!` row (OpenRGB missing) reads
// in 600 --warn. The state's lighting lines come from the tool, so they are text only.
import { FactRows } from "../shared/FactRows";
import shared from "../shared/hardware.module.css";
import type { SleepData } from "./parse";
import { lightRows } from "./sleepWords";

/** The list. */
export function LightsList({ view }: { view: SleepData }) {
  return (
    <section aria-labelledby="sleepmode-lights-h">
      <div className={shared.subhead}>
        <h3 id="sleepmode-lights-h" className="hud-label">
          RGB lights
        </h3>
      </div>
      <FactRows
        rows={lightRows(view).map(({ label, text, title, isWarn }) => ({
          label,
          value: text,
          title,
          isWarn,
        }))}
      />
    </section>
  );
}
