// One subagent under its manager in the tree. On the phone and the classic chat it is a plain
// read-only row; where the page passes `onOpen` (Home) the whole row is a button that opens its
// read-only transcript. Either way a subagent can't be messaged. Its model is text in the row,
// unless the page draws a model button under it.
import type { ReactNode } from "react";
import type { AgentNode, SubagentNode } from "../../api";
import { useCopyContext } from "../../context";
import { subagentContext } from "../agentContext";
import styles from "../agents.module.css";
import { StateLabel } from "../StateLabel";
import { subagentStateLook } from "../stateWords";
import treeStyles from "./tree.module.css";

interface SubagentRowProps {
  sub: SubagentNode;
  /** The agent it works for. */
  agent: AgentNode;
  /** Opens its transcript; absent means the row isn't a button. */
  onOpen?: () => void;
  /** Whether its transcript is the one open now. */
  isOpen?: boolean;
  /** Controls under the row; with them the row doesn't also name the model. */
  actions?: ReactNode;
}

/** A subagent's row. */
export function SubagentRow({ sub, agent, onOpen, isOpen = false, actions }: SubagentRowProps) {
  const name = sub.description || sub.kind;
  const context = useCopyContext(() => subagentContext(agent, sub));
  const body = (
    <>
      <span className={styles.agentTitle}>
        <span className={styles.agentName}>{name}</span>
        <span className={styles.kind}>subagent · read-only</span>
      </span>
      <StateLabel look={subagentStateLook(sub.state)} />
      {sub.progress && <span className={styles.task}>{sub.progress}</span>}
      {!actions && sub.modelLabel && <span className={styles.meta}>{sub.modelLabel}</span>}
    </>
  );
  if (!onOpen) {
    return (
      <li className={styles.sub} onContextMenu={context.onContextMenu}>
        {context.menu}
        {body}
        {actions}
      </li>
    );
  }
  return (
    <li onContextMenu={context.onContextMenu}>
      {context.menu}
      <button
        type="button"
        className={`${styles.sub} ${treeStyles.subButton} ${isOpen ? styles.selected : ""}`}
        data-sub-id={sub.id}
        aria-current={isOpen ? "true" : undefined}
        aria-label={`Read ${name} (read-only transcript)`}
        onClick={onOpen}
      >
        {body}
      </button>
      {actions}
    </li>
  );
}
