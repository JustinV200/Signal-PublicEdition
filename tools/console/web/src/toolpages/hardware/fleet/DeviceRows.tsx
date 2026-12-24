// A list of the owner's devices as rows: name, system in words, and a state as a shape plus a
// word (`online`, or `offline` with when it was last seen). Names are text; a long one wraps and
// carries its full text as a tooltip. The rows keep the order they come in (by name).
import { StateTag } from "../../../ui";
import { lastSeenWords, systemWords } from "./fleetWords";
import type { FleetDevice } from "./parse";
import styles from "./fleet.module.css";

/** The rows of `devices`. */
export function DeviceRows({ devices, now }: { devices: readonly FleetDevice[]; now: number }) {
  return (
    <ul className={styles.rows}>
      {devices.map((device, index) => (
        <li key={`${index}:${device.name}`} className={styles.row}>
          <span className={styles.name} title={device.name}>
            {device.name}
            {device.isThisPc && <span className={styles.here}>This PC</span>}
          </span>
          <span className={styles.system}>{systemWords(device.system)}</span>
          <span className={styles.state}>
            <StateTag
              shape={device.isOnline ? "disc" : "ring"}
              word={device.isOnline ? "online" : "offline"}
              isStrong
            />
            {!device.isOnline && (
              <span className={styles.seen}>{lastSeenWords(device.lastSeen, now)}</span>
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}
