// The Fleet view: "3 of 5 online", the PCs, then the phones with the ones paired with this console,
// and one quiet line on what the list is. Read only: no button, nothing to start or stop. A bad
// phone file is a line inside the phones block; it never hides the devices.
import { useMemo } from "react";
import { useTicker } from "../../../time";
import type { ListState } from "../../frame";
import shared from "../shared/hardware.module.css";
import { DeviceRows } from "./DeviceRows";
import { isOnlyThisPc, summaryWords } from "./fleetWords";
import { PairedPhones } from "./PairedPhones";
import { parseFleetView } from "./parse";
import styles from "./fleet.module.css";

// The day words are by the day; a slow tick keeps "today" right past midnight.
const TICK_MS = 60_000;
const ONLY_THIS_PC =
  "Only this PC so far. To add a device, install Tailscale on it and sign in with the same login.";
const WHAT_IT_IS =
  "Devices signed in to Tailscale with your login. Online means reachable through Tailscale, not that Signal runs there.";

/** The sheet's content. */
export function FleetView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseFleetView(data), [data]);
  const now = useTicker(TICK_MS);
  if (!view) return state.empty;
  const pcs = view.devices.filter((device) => !device.isPhone);
  const phones = view.devices.filter((device) => device.isPhone);
  return (
    <div className={styles.view}>
      <p className={styles.summary}>
        {view.devices.length === 0 ? "No devices read" : summaryWords(view.devices)}
      </p>
      {isOnlyThisPc(view.devices) && <p className={styles.quiet}>{ONLY_THIS_PC}</p>}
      <section>
        <h3 className={shared.subhead}>PCs</h3>
        <DeviceRows devices={pcs} now={now} />
      </section>
      <section>
        <h3 className={shared.subhead}>Phones</h3>
        {phones.length > 0 && <DeviceRows devices={phones} now={now} />}
        <PairedPhones access={view.phoneAccess} now={now} />
      </section>
      <p className={styles.quiet}>{WHAT_IT_IS}</p>
    </div>
  );
}
