// The Scheduler's Advanced block (ds7 6), under the frame's facts and buttons: the allowed
// commands (state, list, approve, add/edit/remove, the desktop dialog) and the caps from
// `config.toml`. The provider's `advanced` JSON arrives as `data.extra`; null means not read yet.
import { useMemo } from "react";
import type { AdvancedData } from "../../../frame";
import { CapsFacts } from "./CapsFacts";
import { CommandsBlock } from "./CommandsBlock";
import { parseAdvanced } from "./commandsModel";
import styles from "./advanced.module.css";

/** The slot's content. */
export function SchedulerAdvanced({ data }: { data: AdvancedData }) {
  const view = useMemo(() => parseAdvanced(data.extra), [data.extra]);
  if (!view) return <p className={styles.quiet}>Reading the allowed commands…</p>;
  return (
    <div className={styles.advanced}>
      <h4 className={styles.subhead}>Allowed commands</h4>
      <CommandsBlock initial={view} />
      <h4 className={styles.subhead}>Caps</h4>
      <CapsFacts caps={view.caps} configPath={view.configPath} />
    </div>
  );
}
