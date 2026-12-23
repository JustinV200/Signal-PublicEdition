// The usage page's Advanced block (ds3 agents spec 2): where the state and error
// files are (each with Copy), the last lines of the error log as plain text,
// whether its hooks and status line are in Claude Code, and the Claude sessions
// the state file has seen. All of it is text; nothing from the log is a link or markup.
import { useMemo } from "react";
import { formatClock } from "../../../time";
import { CopyButton } from "../../../ui";
import type { AdvancedData } from "../../frame";
import styles from "../agents.module.css";
import { parseUsageAdvanced } from "./parse";

/** The ids are long; eight characters tell sessions apart and the full id is the tooltip. */
const SHORT_ID_CHARS = 8;

/** The block. */
export function UsageAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseUsageAdvanced(data.extra), [data.extra]);
  if (!extra) return <p className={styles.quiet}>Reading…</p>;
  return (
    <div className={styles.advanced}>
      <dl className={styles.facts}>
        <dt>State file</dt>
        <dd>
          <code>{extra.stateFile}</code>
          <CopyButton text={extra.stateFile} />
        </dd>
        <dt>Errors</dt>
        <dd>
          <code>{extra.errorsFile}</code>
          <CopyButton text={extra.errorsFile} />
        </dd>
        <dt>Claude Code</dt>
        <dd>
          Hooks and status line · {data.status ? (data.status.wired ? "added" : "not added") : "…"}
        </dd>
      </dl>
      {extra.errorsTail.length > 0 ? (
        <pre className={`panel ${styles.errorsTail}`}>{extra.errorsTail.join("\n")}</pre>
      ) : (
        <p className={styles.quiet}>no errors logged</p>
      )}
      <h4 className={styles.subhead}>Sessions seen</h4>
      {extra.sessions.length === 0 ? (
        <p className={styles.quiet}>none</p>
      ) : (
        <ul className={styles.seen}>
          {extra.sessions.map((session) => (
            <li key={session.id}>
              <code title={session.id}>{session.id.slice(0, SHORT_ID_CHARS)}</code>
              <span>
                {session.agents} {session.agents === 1 ? "subagent" : "subagents"}
              </span>
              {session.updatedAt && <span>updated {formatClock(session.updatedAt)}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
