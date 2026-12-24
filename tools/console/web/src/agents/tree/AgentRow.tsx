// One agent's row in the tree: the row button (name and kind, state in words, task, model and
// cost, ctx %), an `N new` badge, that it is a private job, why it was moved off a local model, then its subagents behind the shared fold, then whatever the
// page draws under it (Home's model button, a manager's Pin and Close, its waits). Actions are
// siblings of the row button, never inside it, so they don't pick the agent. Right-click copies its
// context for another agent.
import type { ReactNode } from "react";
import type { AgentNode, SubagentNode } from "../../api";
import { useCopyContext } from "../../context";
import { agentContext } from "../agentContext";
import { modelText, SwitchLine } from "../model";
import styles from "../agents.module.css";
import { SubagentFold } from "../fold";
import { MarkLine } from "../mark";
import { StateLabel } from "../StateLabel";
import { activityLook, agentLook, costWords, CTX_TITLE } from "../stateWords";
import { Mark } from "../../ui";
import { SubagentRow } from "./SubagentRow";
import treeStyles from "./tree.module.css";
import { UnreadBadge } from "./UnreadBadge";

const KIND_WORDS: Record<AgentNode["role"], string> = {
  main: "main",
  manager: "manager",
  adopted: "adopted",
  helper: "helper",
};

/** `Apply to the Stripe posting · 40%`: the task with its reported percent (D5); `no task` when none. */
function taskWords(node: AgentNode): string {
  const task = node.task || "no task";
  return node.progressPct === null ? task : `${task} · ${Math.round(node.progressPct)}%`;
}

function privateWords(waitingFor: string | null | undefined): string {
  return waitingFor ? `Private, waiting: ${waitingFor}.` : "Private";
}

export interface AgentRowProps {
  node: AgentNode;
  isSelected: boolean;
  /** Epoch ms, for `idle since today 09:12`. */
  now: number;
  onPick: () => void;
  renderAfter?: (node: AgentNode) => ReactNode;
  /** Controls under the row (Home's model button, Pin and Close). */
  renderActions?: (node: AgentNode) => ReactNode;
  /** The model and cost line names the model; false where the actions have a button that does. */
  isModelInMeta?: boolean;
  /** Controls under a running subagent's row (Home's model button). */
  renderSubActions?: (node: AgentNode, sub: SubagentNode) => ReactNode;
  /** Makes each subagent a button (Home); without it they are read-only rows. */
  onOpenSubagent?: (agentId: string, sub: SubagentNode) => void;
  openSubagentId?: string | null;
}

/** An agent's row as an `li`; managers carry `data-agent-id` for the page's key shortcuts. */
export function AgentRow({
  node,
  isSelected,
  now,
  onPick,
  renderAfter,
  renderActions,
  isModelInMeta = true,
  renderSubActions,
  onOpenSubagent,
  openSubagentId = null,
}: AgentRowProps) {
  const ctx = node.ctxPct === null ? null : Math.round(node.ctxPct);
  const context = useCopyContext(() => agentContext(node));
  return (
    <li
      data-agent-id={node.role === "main" ? undefined : node.id}
      onContextMenu={context.onContextMenu}
    >
      {context.menu}
      <button
        type="button"
        data-row="agent"
        className={`${styles.agent} ${isSelected ? styles.selected : ""}`}
        aria-current={isSelected ? "true" : undefined}
        onClick={onPick}
      >
        <span className={styles.agentTitle}>
          <span className={styles.agentName}>{node.name}</span>
          <span className={styles.kind}>{KIND_WORDS[node.role]}</span>
        </span>
        <span className={treeStyles.stateGroup}>
          <UnreadBadge count={node.unread} />
          <StateLabel look={activityLook(node, now) ?? agentLook(node)} />
        </span>
        <span className={styles.task}>{taskWords(node)}</span>
        <MarkLine mark={node.mark} />
        <span className={styles.meta}>
          {isModelInMeta && `${modelText(node)} · `}
          {costWords(node.costUsd)}
        </span>
        <span className={styles.ctx} title={CTX_TITLE}>
          ctx <b>{ctx === null ? "?" : `${ctx}%`}</b>
          {ctx !== null && (
            <span className={styles.meter} aria-hidden="true">
              <i style={{ width: `${Math.min(100, ctx)}%` }} />
            </span>
          )}
        </span>
      </button>
      {node.isPrivate && (
        <p className={treeStyles.private}>
          <Mark shape="lock" /> {privateWords(node.waitingFor)}
        </p>
      )}
      {/* The page's actions hold the line themselves, above their open panel. */}
      {renderActions ? renderActions(node) : <SwitchLine node={node} />}
      {node.movedWhy && (
        <p className={treeStyles.moved}>
          <Mark shape="clock" /> {node.movedWhy}
        </p>
      )}
      <SubagentFold
        agentId={node.id}
        agentName={node.name}
        count={node.subagents.length}
        buttonClassName={styles.subsToggle}
        listClassName={styles.subs}
      >
        {node.subagents.map((sub) => (
          <SubagentRow
            key={sub.id}
            sub={sub}
            agent={node}
            isOpen={sub.id === openSubagentId}
            onOpen={onOpenSubagent && (() => onOpenSubagent(node.id, sub))}
            // A finished one can't be moved; one whose model isn't known shows nothing.
            actions={
              sub.state === "running" && sub.modelLabel !== null
                ? renderSubActions?.(node, sub)
                : undefined
            }
          />
        ))}
      </SubagentFold>
      {renderAfter?.(node)}
    </li>
  );
}
