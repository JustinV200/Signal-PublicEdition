// The sessions page's Advanced block (ds3 agents spec 1): how many agents the daemon
// has on record, where the worktrees live (with Copy) and the context-handoff
// threshold. Nothing about sockets, endpoints or tokens.
import { useMemo } from "react";
import { CopyButton } from "../../../ui";
import type { AdvancedData } from "../../frame";
import styles from "../agents.module.css";
import { parseSessionsAdvanced } from "./parse";

/** The block. */
export function SessionsAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseSessionsAdvanced(data.extra), [data.extra]);
  if (!extra) return <p className={styles.quiet}>Reading…</p>;
  return (
    <div className={styles.advanced}>
      <dl className={styles.facts}>
        <dt>Agents on record</dt>
        <dd>
          {extra.onRecord} ({extra.live} live)
        </dd>
        <dt>Worktrees</dt>
        <dd>
          <code>{extra.worktrees}</code>
          <CopyButton text={extra.worktrees} />
        </dd>
        <dt>Handoff at</dt>
        <dd>{extra.handoffPct === null ? "not set" : `${extra.handoffPct}% of context`}</dd>
      </dl>
      <p className={styles.quiet}>Change it in Settings &gt; Advanced.</p>
    </div>
  );
}
