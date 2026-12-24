// The sessions page's view (ds3 agents spec 1): a summary line, Main's row, then every
// manager as a task grouped by status. It reads the shell's SSE agent tree (no poll, so
// a percent or an approval moves a row at once) and merges the provider's details
// (worktree, next step) by agent id. Loading and empty states are words with a mark.
import { useMemo } from "react";
import { agentContext, MarkLine, missingMainContext } from "../../../agents";
import { modelText } from "../../../agents/model";
import { agentStateLook, costWords } from "../../../agents/stateWords";
import { useCopyContext } from "../../../context";
import { useStore } from "../../../state";
import { Button, Mark } from "../../../ui";
import type { EventsData, ListState } from "../../frame";
import { CtxMeter } from "./CtxMeter";
import { groupTasks, summaryLine, TASK_LOOKS } from "./deriveTask";
import { DoneGroup } from "./DoneGroup";
import { ManagerRow } from "./ManagerRow";
import { parseSessionsRead } from "./parse";
import styles from "./sessions.module.css";

/** Main's row: its state, context, model, cost and task, or `stopped` when it doesn't exist. */
function MainRow() {
  const { state, dispatch } = useStore();
  const main = state.agents.tree?.main ?? null;
  const look = agentStateLook(main?.state ?? null);
  const context = useCopyContext(() => (main ? agentContext(main) : missingMainContext()));
  const openInHome = () => {
    dispatch({ type: "target", agent: null });
    dispatch({ type: "view", view: "home" });
  };
  return (
    <div className={styles.mainRow} onContextMenu={context.onContextMenu}>
      {context.menu}
      <span className={styles.name}>Main</span>
      <span className={styles.tag}>
        <Mark shape={look.shape} /> {look.word}
      </span>
      {main ? (
        <>
          <CtxMeter pct={main.ctxPct} />
          <span className={styles.quiet}>
            {(main.modelLabel ?? main.model) ? `${modelText(main)} · ` : ""}
            {costWords(main.costUsd)}
          </span>
          {main.task && <span className={styles.quiet}>{main.task}</span>}
          <MarkLine mark={main.mark} />
        </>
      ) : (
        <span className={styles.quiet}>start it on Home</span>
      )}
      <span className={styles.acts}>
        <Button onClick={openInHome}>Open in Home</Button>
      </span>
    </div>
  );
}

/** The sessions sheet's content. */
export function SessionsView({ data, state }: { data: EventsData; state: ListState }) {
  const { app, read } = data;
  const details = useMemo(() => parseSessionsRead(read), [read]);
  const tree = app.agents.tree;
  const groups = useMemo(
    () => groupTasks(tree, app.agents.approvals, details),
    [tree, app.agents.approvals, details],
  );
  if (!tree) {
    return (
      <p className={styles.loading} role="status">
        <Mark shape="dashedRing" /> Reading the agent tree…
      </p>
    );
  }
  return (
    <div className={styles.sessions}>
      {groups.length > 0 && <p className={styles.quiet}>{summaryLine(groups)}</p>}
      <MainRow />
      {groups.length === 0
        ? state.empty
        : groups.map((group) => (
            <section key={group.status} className={styles.group}>
              <h3 className={styles.groupHead}>
                {TASK_LOOKS[group.status].heading}{" "}
                <span className={styles.count}>{group.tasks.length}</span>
              </h3>
              {group.status === "done" ? (
                <DoneGroup tasks={group.tasks} />
              ) : (
                <ul className={styles.rows}>
                  {group.tasks.map((task) => (
                    <ManagerRow key={task.node.id} task={task} />
                  ))}
                </ul>
              )}
            </section>
          ))}
    </div>
  );
}
