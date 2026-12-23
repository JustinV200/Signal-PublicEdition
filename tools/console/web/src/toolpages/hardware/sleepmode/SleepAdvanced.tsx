// The Sleep mode's Advanced block (ds6 spec 3): `Wake and lights` facts (the wake task, the
// keeper, the projector match, the OpenRGB profiles) and the state file and log with Copy. No
// button: Sleep now and Wake are in the view. The slot gets no view data, so the wake task and
// keeper read the provider's last served values in `extra`.
import { useMemo } from "react";
import type { AdvancedData } from "../../frame";
import shared from "../shared/hardware.module.css";
import { PathRow } from "../shared/PathRow";
import { parseSleepAdvanced } from "./parse";
import { advancedWords } from "./sleepWords";

/** The block. */
export function SleepAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseSleepAdvanced(data.extra), [data.extra]);
  if (!extra) return <p className={shared.caption}>Reading…</p>;
  const words = advancedWords(extra);
  return (
    <div className={shared.advanced}>
      <dl className={shared.facts}>
        <dt>Wake task</dt>
        <dd>{words.wakeTask}</dd>
        <dt>Keeper</dt>
        <dd>{words.keeper}</dd>
        <dt>Projector</dt>
        <dd>
          {extra.projectorMatch ? (
            <>
              matched by <code>{extra.projectorMatch}</code>, {words.projectorSource}; it stays on
              and shows the night sky
            </>
          ) : (
            "none set; every screen goes dark"
          )}
        </dd>
        <dt>OpenRGB profiles</dt>
        <dd>wake loads day, else the sleepmode-before snapshot sleep saved</dd>
        <PathRow label="State file" path={extra.stateFile} />
        <PathRow label="Log" path={extra.log} />
      </dl>
    </div>
  );
}
