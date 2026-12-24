// The conversation's head for the agent shown: its name and role, its state
// in words, ctx %, model and cost, and its controls. Clear (a fresh session
// from a handoff) shows while it runs; Start shows for main whenever main
// isn't running (stopped, missing, or the keeper gave up), and Restart for a
// manager in `error`, with the error in words and, for a manager, that Restart makes a new
// worktree. Before the first tree arrives
// its state reads `unknown` with no controls, so Start never flashes on load. A marked agent gets
// the room mark's full block. Right-click copies its context for another agent; beside the error a
// button does. `showModelReason` (the phone page) adds why it runs on its model.
import { clearAgent, restartAgent, startMain } from "../api";
import { CopyContextButton, useCopyContext } from "../context";
import { agentFix, agentLabel, targetAgent, useStore } from "../state";
import { Button } from "../ui";
import { agentContext, missingMainContext } from "./agentContext";
import styles from "./agents.module.css";
import { StateLabel } from "./StateLabel";
import {
  agentLook,
  agentStateLook,
  CLEAR_TITLE,
  costWords,
  CTX_TITLE,
  errorWords,
} from "./stateWords";
import { MarkBlock } from "./mark";
import { isSwitching, modelText, SwitchLine, SWITCHING_WORDS } from "./model";
import { useAgentCall } from "./useAgentCall";
import { useMarkShownRead } from "./useMarkShownRead";

const MAIN_SUB = "Hands every job to a manager, then reports back.";
const MANAGER_SUB = "Manager. Message it directly here.";

/** The head for the targeted agent (main by default). */
export function AgentHead({ showModelReason = false }: { showModelReason?: boolean }) {
  const { state } = useStore();
  const node = targetAgent(state.agents);
  const isMain = !node || node.role === "main";
  const hasTree = state.agents.tree !== null;
  const fix = hasTree ? agentFix(node, isMain) : null;
  const call = useAgentCall();
  // Off while it moves to another source; Stop stays, and calls the move off.
  const offReason = isSwitching(node) ? SWITCHING_WORDS : undefined;
  // Seeing this head means the chat is shown: its new messages count as read.
  useMarkShownRead(node);
  const hasError = node?.state === "error" && !node.waitsTurn && Boolean(node.error);
  const context = useCopyContext(() => (node ? agentContext(node) : missingMainContext()));
  const runFix = () => call.run(fix === "start" || !node ? startMain : () => restartAgent(node.id));

  return (
    <header className={styles.head} onContextMenu={context.onContextMenu}>
      {context.menu}
      <div className={styles.headTitle}>
        <h1>{agentLabel(node)}</h1>
        <p>{isMain ? MAIN_SUB : MANAGER_SUB}</p>
      </div>
      <div className={styles.stats}>
        <StateLabel look={hasTree ? agentLook(node) : agentStateLook("unknown")} />
        {node && (
          <>
            <span title={CTX_TITLE}>
              ctx {node.ctxPct === null ? "?" : `${Math.round(node.ctxPct)}%`}
            </span>
            {(node.modelLabel ?? node.model) && <span>{modelText(node)}</span>}
            <span>{costWords(node.costUsd)}</span>
          </>
        )}
        {node && !fix && (
          // A span carries the tooltip: ui/Button has no title prop.
          <span title={CLEAR_TITLE}>
            <Button
              pending={call.isPending}
              offReason={offReason}
              onClick={() => call.run(() => clearAgent(node.id))}
            >
              Clear
            </Button>
          </span>
        )}
        {fix && (
          <Button primary pending={call.isPending} offReason={offReason} onClick={runFix}>
            {fix === "start" ? "Start" : "Restart"}
          </Button>
        )}
        {node && hasError && <CopyContextButton info={() => agentContext(node)} />}
      </div>
      {showModelReason && node && <SwitchLine node={node} />}
      {showModelReason && node?.modelWhy && (
        <p className={styles.reason}>
          {modelText(node)}: {node.modelWhy}
        </p>
      )}
      {node && <MarkBlock node={node} />}
      {node && hasError && <p className={styles.error}>{errorWords(node)}</p>}
      {call.error && (
        <p role="alert" className={styles.error}>
          That didn't work: {call.error}
        </p>
      )}
    </header>
  );
}
