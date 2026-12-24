// One subagent under a manager's task row: its kind, state in words with a mark, and its live
// progress line. Right-click copies its context for another agent.
import { subagentContext } from "../../../agents";
import { subagentStateLook } from "../../../agents/stateWords";
import type { AgentNode, SubagentNode } from "../../../api";
import { useCopyContext } from "../../../context";
import { Mark } from "../../../ui";
import styles from "./sessions.module.css";

/** The line for `sub`, which works for `agent`. */
export function SubagentLine({ agent, sub }: { agent: AgentNode; sub: SubagentNode }) {
  const look = subagentStateLook(sub.state);
  const context = useCopyContext(() => subagentContext(agent, sub));
  return (
    <li onContextMenu={context.onContextMenu}>
      {context.menu}
      <span aria-hidden="true">└</span>
      <span>{sub.kind}</span>
      <span aria-hidden="true">·</span>
      <span className={styles.subState}>
        <Mark shape={look.shape} /> {look.word}
      </span>
      {sub.progress && (
        <>
          <span aria-hidden="true">·</span>
          <span>{sub.progress}</span>
        </>
      )}
    </li>
  );
}
