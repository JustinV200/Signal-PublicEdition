// One manager as a task row (ds3 agents spec 1): tag, name and percent; what the owner
// has to do; the next step; worktree, branch, model, cost and context; its subagents
// behind an `N subagents` toggle. The bottom hairline is the progress bar; a needs-you row has a `!` and a
// 2px left rule besides its word and mark. Everything shown is a text node.
import { useState } from "react";
import type { CSSProperties } from "react";
import { restartAgent } from "../../../api";
import { MarkLine, SubagentFold } from "../../../agents";
import { modelText } from "../../../agents/model";
import { agentLook, costWords, subagentStateLook } from "../../../agents/stateWords";
import { useStore } from "../../../state";
import { Button, Mark } from "../../../ui";
import { CtxMeter } from "./CtxMeter";
import { TASK_LOOKS } from "./deriveTask";
import type { DerivedTask } from "./deriveTask";
import styles from "./sessions.module.css";

const MAX_PCT = 100;

/** The row for `task`. */
export function ManagerRow({ task }: { task: DerivedTask }) {
  const { node, details, status, you, next, pct } = task;
  const { dispatch } = useStore();
  const [isRestarting, setIsRestarting] = useState(false);
  const [restartError, setRestartError] = useState<string | null>(null);
  const look = TASK_LOOKS[status];
  const isNeeds = status === "needs_you";
  const hasFailed = node.state === "error" && !node.waitsTurn;

  const restart = async () => {
    setIsRestarting(true);
    setRestartError(null);
    try {
      await restartAgent(node.id);
    } catch (failure) {
      setRestartError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setIsRestarting(false);
    }
  };
  const openInHome = () => {
    dispatch({ type: "target", agent: node.id });
    dispatch({ type: "view", view: "home" });
  };

  // `no worktree` is a fact only for an adopted session or when the details say so; with no
  // details read (the provider's read failed) the worktree is unknown, so the item is left out.
  const hasNoWorktree = !details?.worktreeFolder && (details !== null || node.role === "adopted");
  return (
    <li
      className={`${styles.row} ${isNeeds ? styles.needs : ""}`}
      style={{ "--pct": `${Math.min(MAX_PCT, pct)}%` } as CSSProperties}
    >
      <div className={styles.line1}>
        <span className={styles.tag}>
          {isNeeds && <span aria-hidden="true">! </span>}
          <Mark shape={look.mark} /> {look.word}
        </span>
        <span>
          <span className={styles.name}>{node.name || node.id}</span>
          {node.role === "adopted" && <span className={styles.quiet}> adopted</span>}
          <span className={styles.pct}>{pct}%</span>
        </span>
        <span className={styles.acts}>
          <Button onClick={openInHome}>Open in Home</Button>
          {hasFailed && (
            <Button onClick={() => void restart()} pending={isRestarting}>
              Restart
            </Button>
          )}
        </span>
        <MarkLine mark={node.mark} className={styles.mark} />
        {you && (
          <span className={styles.you} title={you}>
            YOU: {you}
          </span>
        )}
        {next && (
          <span className={styles.next} title={next}>
            next: {next}
          </span>
        )}
        <span className={styles.meta}>
          {details?.worktreeFolder ? (
            <span title={details.worktree ?? undefined}>worktree {details.worktreeFolder}</span>
          ) : (
            hasNoWorktree && <span>no worktree</span>
          )}
          {node.branch && (
            <span>
              branch <code>{node.branch}</code>
            </span>
          )}
          {(node.modelLabel ?? node.model) && <span>{modelText(node)}</span>}
          <span>{costWords(node.costUsd)}</span>
          <CtxMeter pct={node.ctxPct} />
          {node.waitsTurn && <span>{agentLook(node).word}</span>}
          <span className={styles.id}>{node.id}</span>
          {hasFailed && (
            <span>
              <Mark shape="cross" /> error · {node.error || "no reason"}
            </span>
          )}
        </span>
        {restartError && <span className={styles.failed}>failed: {restartError}</span>}
        <SubagentFold
          agentId={node.id}
          agentName={node.name || node.id}
          count={node.subagents.length}
          buttonClassName={styles.subsToggle}
          listClassName={styles.subs}
        >
          {node.subagents.map((sub) => {
            const subLook = subagentStateLook(sub.state);
            return (
              <li key={sub.id}>
                <span aria-hidden="true">└</span>
                <span>{sub.kind}</span>
                <span aria-hidden="true">·</span>
                <span className={styles.subState}>
                  <Mark shape={subLook.shape} /> {subLook.word}
                </span>
                {sub.progress && (
                  <>
                    <span aria-hidden="true">·</span>
                    <span>{sub.progress}</span>
                  </>
                )}
              </li>
            );
          })}
        </SubagentFold>
      </div>
    </li>
  );
}
