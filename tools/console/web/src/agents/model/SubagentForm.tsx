// Asking a parent to move a running subagent: the model to use, then restart it now (asked
// first, since that cuts its work off) or use it for the next one. It only asks: the parent
// decides, so the line afterwards says "asked".
import { useEffect, useId, useRef, useState } from "react";
import { askSubagentModel } from "../../api";
import type { AgentNode, ModelMenu, SubagentNode } from "../../api";
import { Button, ConfirmInPlace, Mark, Select } from "../../ui";
import styles from "./model.module.css";
import { agentWords, askFailedWords, RESTART_ARM_MS, subagentChoices } from "./modelWords";
import { useErrorWords } from "./useModelOptions";

interface SubagentFormProps {
  parent: AgentNode;
  sub: SubagentNode;
  /** The parent's own menu: what it refuses, a subagent can't be given. */
  menu: ModelMenu;
}

/** The select, the two buttons and the question; or why there is nothing to choose. */
export function SubagentForm({ parent, sub, menu }: SubagentFormProps) {
  const { choices, reason } = subagentChoices(menu);
  const [picked, setPicked] = useState(sub.model);
  const [isAsking, setIsAsking] = useState(false);
  const [isPending, setIsPending] = useState(false);
  const [said, setSaid] = useState<{ isDone: boolean; words: string } | null>(null);
  const wordsOf = useErrorWords();
  const restartRef = useRef<HTMLSpanElement>(null);
  const wasAsking = useRef(false);
  const selectId = useId();
  const name = agentWords(parent);
  const model = choices.find((choice) => choice.value === picked) ?? choices[0];

  // `No` (and a `Yes` that is done) returns focus to the button that asked.
  useEffect(() => {
    if (wasAsking.current && !isAsking) restartRef.current?.querySelector("button")?.focus();
    wasAsking.current = isAsking;
  }, [isAsking]);

  if (reason !== null) {
    return (
      <p className={styles.line}>
        <Mark shape="cross" /> {reason}
      </p>
    );
  }

  // Off without `disabled`, so the pressed button keeps focus while the request runs.
  const asking = isPending ? `Asking ${name}…` : undefined;

  const ask = async (when: "now" | "next") => {
    setSaid(null);
    setIsPending(true);
    try {
      await askSubagentModel(parent.id, sub.id, model.value, when);
      const words =
        when === "now"
          ? `Asked ${name} to restart it on ${model.label}.`
          : `Asked ${name} to use ${model.label} for the next one. It reads this when its turn ends.`;
      setSaid({ isDone: true, words });
    } catch (failed) {
      setSaid({ isDone: false, words: askFailedWords(wordsOf(failed)) });
    }
    setIsPending(false);
  };

  return (
    <>
      <label className={styles.field} htmlFor={selectId}>
        Model
        <Select id={selectId} options={choices} value={model.value} onChange={setPicked} />
      </label>
      <p className={styles.line}>
        A running subagent can't change model. {name} is asked to do one of these:
      </p>
      <div className={styles.actions}>
        <span ref={restartRef}>
          <Button onClick={() => setIsAsking(true)} offReason={asking}>
            Restart on this model
          </Button>
        </span>
        <Button onClick={() => void ask("next")} offReason={asking}>
          Use for the next one
        </Button>
      </div>
      {asking && (
        <p className={styles.line} role="status">
          <Mark shape="half" /> {asking}
        </p>
      )}
      {said && (
        <p className={styles.line} role="status">
          <Mark shape={said.isDone ? "check" : "cross"} /> {said.words}
        </p>
      )}
      {isAsking && (
        <div className={styles.foot}>
          <ConfirmInPlace
            question={`Restart it now? This cuts what ${name} is doing, and other subagents it's waiting on may stop too. File edits stay. This subagent's conversation doesn't.`}
            armAfterMs={RESTART_ARM_MS}
            onYes={async () => {
              await ask("now");
              setIsAsking(false);
            }}
            onNo={() => setIsAsking(false)}
          />
        </div>
      )}
    </>
  );
}
