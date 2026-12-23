// The scheduler's caps as read-only facts (ds7 6), read from `config.toml` by the provider.
// All text; the config path has a Copy button.
import { CopyButton } from "../../../../ui";
import type { Caps } from "../data/types";
import styles from "./advanced.module.css";

/** The five caps and the config path. */
export function CapsFacts({ caps, configPath }: { caps: Caps; configPath: string }) {
  return (
    <dl className={styles.facts}>
      <dt>Runs an hour</dt>
      <dd>{caps.globalRunsPerHour} across every schedule</dd>
      <dt>Shortest repeat</dt>
      <dd>{caps.minIntervalMinutes} minutes (also the most often an event is checked)</dd>
      <dt>Catch-up</dt>
      <dd>a run missed while the PC was off runs if under {caps.catchupHours} hours late</dd>
      <dt>Usage guard</dt>
      <dd>
        skips agent work at 5-hour {caps.fiveHourPct}% or weekly {caps.weeklyPct}%
      </dd>
      {configPath && (
        <>
          <dt>Config</dt>
          <dd>
            <code>{configPath}</code>
            <CopyButton text={configPath} />
          </dd>
        </>
      )}
    </dl>
  );
}
