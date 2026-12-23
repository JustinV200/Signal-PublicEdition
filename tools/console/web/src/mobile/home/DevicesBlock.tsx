// Home's DEVICES block, collapsed: `5 on · 1 off` in its summary, and one row
// per device when opened, each a shape (disc on, ring off, `?` unknown), its
// name and the server's words, which carry the state. A status read only: no
// controls (the camera stays on the PC). The desktop's devices poll feeds it.
import type { ReactNode } from "react";
import type { DeviceRow } from "../../api";
import { Mark } from "../../ui";
import { DevicesMeta, useDevices } from "../../views/devices";
import styles from "./home.module.css";

// `?` is plain text: no shape says "unknown". Same marks as Settings' rows.
const MARKS: Record<DeviceRow["state"], ReactNode> = {
  on: <Mark shape="disc" />,
  off: <Mark shape="ring" />,
  unknown: "?",
};

/** `5 on · 1 off · 1 unknown`, each part left out at 0; `checking…` before the first read. */
function countWords(devices: readonly DeviceRow[] | null): string {
  if (!devices) return "checking…";
  const count = (state: DeviceRow["state"]) => devices.filter((d) => d.state === state).length;
  const parts = [`${count("on")} on`, `${count("off")} off`, `${count("unknown")} unknown`];
  return parts.filter((part) => !part.startsWith("0 ")).join(" · ") || "none";
}

/** The collapsed devices block. */
export function DevicesBlock() {
  const { payload, error, readAt } = useDevices();
  const devices = payload?.devices ?? null;
  return (
    <details>
      <summary className={styles.devicesHead}>
        <span className="hud-label">Devices</span>
        <span>{countWords(devices)}</span>
        <DevicesMeta error={error} readAt={readAt} />
      </summary>
      <ul className={styles.devices}>
        {(devices ?? []).map((device) => (
          <li key={device.id} className={styles.device}>
            <span className={styles.deviceMark} aria-hidden="true">
              {MARKS[device.state]}
            </span>
            <span>{device.name}</span>
            <span className={device.state === "on" ? styles.quiet : styles.notOn}>
              {device.words}
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}
