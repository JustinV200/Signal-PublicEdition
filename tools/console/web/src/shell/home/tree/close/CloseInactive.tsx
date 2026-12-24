// `Close all inactive (N)` beside Home's `Agents` title: checks each inactive, unpinned manager,
// asks once in place (naming what stays and which pinned ones are skipped), then closes them. The
// server checks again at removal time, so one that became active or pinned meanwhile is kept and
// the result line says so. Shown only while there is something to close (or a result to read).
import { useState } from "react";
import { closeAgents, getCloseCheck } from "../../../../api";
import type { AgentNode, CloseCheck } from "../../../../api";
import { Button, ConfirmInPlace } from "../../../../ui";
import treeStyles from "../tree.module.css";
import { useFailureWords } from "../useFailureWords";
import { closeAllQuestion, closeResultWords } from "./closeWords";
import styles from "./close.module.css";
import { useCloseCheck } from "./useCloseCheck";

/** A manager and what its check found; `check` is null when the check failed. */
interface Candidate {
  node: AgentNode;
  check: CloseCheck | null;
}

/** A check that found nothing: stands in for one that failed, so the count stays right. */
function emptyCheck(name: string): CloseCheck {
  return {
    name,
    pinned: false,
    subagentsRunning: 0,
    waits: 0,
    hasWorktree: false,
    uncommitted: null,
    unlandedCommits: null,
    branch: null,
    target: null,
  };
}

/** The close-all button, its confirm and its result line; `managers` is the tree's managers. */
export function CloseInactive({ managers }: { managers: readonly AgentNode[] }) {
  const wordsOf = useFailureWords();
  const [line, setLine] = useState("");
  const inactive = managers.filter((node) => node.activity === "inactive");
  const closable = inactive.filter((node) => !node.pinned);
  const pinnedNames = inactive.filter((node) => node.pinned).map((node) => node.name);
  const { step, start, stop, anchorRef } = useCloseCheck<Candidate[]>(() =>
    Promise.all(
      closable.map(async (node) => ({
        node,
        check: await getCloseCheck(node.id).catch(() => null),
      })),
    ),
  );

  const closeAll = async (candidates: readonly Candidate[]) => {
    try {
      const result = await closeAgents(
        candidates.map(({ node }) => node.id),
        true,
      );
      const nameOf = (id: string) => candidates.find(({ node }) => node.id === id)?.node.name ?? id;
      setLine(
        closeResultWords(
          result.removed.length,
          result.skipped.map((row) => ({ name: nameOf(row.agent), reason: row.reason })),
        ),
      );
    } catch (error) {
      setLine(`Couldn't close the inactive managers: ${wordsOf(error)}`);
    }
    stop();
  };

  const question = (candidates: readonly Candidate[]) =>
    closeAllQuestion(
      candidates.map(({ node, check }) => check ?? emptyCheck(node.name)),
      pinnedNames,
      candidates.filter(({ check }) => check === null).length,
      candidates.filter(({ node }) => node.named !== null).map(({ node }) => node.name),
    );

  return (
    // display: contents, so the wrapper only gives focus a place to return to.
    <span ref={anchorRef} className={styles.anchor}>
      {step.kind === "idle" && closable.length > 0 && (
        <Button
          title="Stop every inactive manager that isn't pinned. Worktrees and branches stay."
          onClick={() => {
            setLine("");
            start();
          }}
        >
          {`Close all inactive (${closable.length})`}
        </Button>
      )}
      {step.kind === "checking" && (
        <span className={styles.checking} role="status">
          Checking…
        </span>
      )}
      {step.kind === "asking" && (
        <ConfirmInPlace
          question={question(step.data)}
          onYes={() => closeAll(step.data)}
          onNo={stop}
        />
      )}
      {line && (
        <p className={treeStyles.line} role="status">
          {line}
        </p>
      )}
    </span>
  );
}
