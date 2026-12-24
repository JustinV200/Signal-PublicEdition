// Close on one manager's row (Home, desktop only): `Checking…`, then a confirm in the row's
// place saying what stops and what stays (worktree and branch always stay), then the close. A
// failed check still asks, with that said. A close the server skipped or failed says so under
// the row; a closed row is simply gone from the tree.
import { useState } from "react";
import { closeAgents, getCloseCheck } from "../../../../api";
import type { AgentNode, CloseCheck } from "../../../../api";
import { Button, ConfirmInPlace } from "../../../../ui";
import treeStyles from "../tree.module.css";
import { useFailureWords } from "../useFailureWords";
import { closeQuestion, closeResultWords } from "./closeWords";
import styles from "./close.module.css";
import { useCloseCheck } from "./useCloseCheck";

const CLOSE_TITLE =
  "Stop it and its subagents and take it off the tree. Its worktree and branch stay. (Delete)";

/** The Close button, its confirm and its result line for one manager. */
export function CloseControl({ node }: { node: AgentNode }) {
  const wordsOf = useFailureWords();
  const [line, setLine] = useState("");
  const { step, start, stop, anchorRef } = useCloseCheck<CloseCheck | null>(() =>
    getCloseCheck(node.id).catch(() => null),
  );

  const close = async () => {
    try {
      const result = await closeAgents([node.id], false);
      setLine(
        closeResultWords(
          0,
          result.skipped.map((row) => ({ name: node.name, reason: row.reason })),
        ),
      );
    } catch (error) {
      setLine(`Couldn't close ${node.name}: ${wordsOf(error)}`);
    }
    stop();
  };

  return (
    // display: contents, so the wrapper only gives focus a place to return to.
    <span ref={anchorRef} className={styles.anchor}>
      {step.kind === "idle" && (
        <Button
          ariaLabel={`Close ${node.name}`}
          title={CLOSE_TITLE}
          onClick={() => {
            setLine("");
            start();
          }}
        >
          Close
        </Button>
      )}
      {step.kind === "checking" && (
        <span className={styles.checking} role="status">
          Checking…
        </span>
      )}
      {step.kind === "asking" && (
        <ConfirmInPlace
          question={closeQuestion(step.data, node.name, node.named !== null)}
          onYes={close}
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
