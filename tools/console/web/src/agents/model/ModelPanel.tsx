// One agent's model panel: reads what it could switch to, and switches on a press. A switch
// that works closes the panel; one that fails says why and leaves it open. A move to another
// source is asked about first; Yes closes the panel and the line under the row takes over.
import { useEffect, useRef, useState } from "react";
import { switchModel } from "../../api";
import type { AgentNode, ModelOption } from "../../api";
import { ConfirmInPlace } from "../../ui";
import styles from "./model.module.css";
import { modelText, RESTART_ARM_MS, restartQuestion, switchFailedWords } from "./modelWords";
import { focusPanel, PanelFrame } from "./PanelFrame";
import { PanelView } from "./PanelView";
import { useErrorWords, useModelOptions } from "./useModelOptions";

interface ModelPanelProps {
  id: string;
  node: AgentNode;
  /** Closes the panel and puts focus back on its button. */
  onClose: () => void;
  /** A move to another source that the daemon didn't take, in words. */
  onMoveFailed?: (words: string) => void;
}

/** The panel under an agent's row. */
export function ModelPanel({ id, node, onClose, onMoveFailed }: ModelPanelProps) {
  const { menu, error, retry } = useModelOptions(node.id, node.model);
  const wordsOf = useErrorWords();
  const [savingLabel, setSavingLabel] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [focusedRef, setFocusedRef] = useState<string | null>(null);
  // The other source's model asked about, and the row to go back to on No.
  const [asking, setAsking] = useState<{ option: ModelOption; row: Element | null } | null>(null);
  // A switch that ends after Escape must not close whatever is open by then.
  const isOpen = useRef(true);
  useEffect(() => {
    isOpen.current = true;
    return () => void (isOpen.current = false);
  }, []);

  const options = menu?.groups.flatMap((group) => group.options) ?? [];
  const current = options.find((option) => option.isCurrent) ?? options[0];
  const activeRef = options.some((option) => option.ref === focusedRef)
    ? focusedRef
    : (current?.ref ?? null);

  const pick = async (option: ModelOption) => {
    setFailure(null);
    setSavingLabel(option.label);
    try {
      await switchModel(node.id, option.ref);
      if (isOpen.current) onClose();
    } catch (failed) {
      const words = switchFailedWords(wordsOf(failed), modelText(node));
      if (!isOpen.current) return;
      setSavingLabel(null);
      setFailure(words);
    }
  };

  const move = async (option: ModelOption) => {
    onClose();
    try {
      await switchModel(node.id, option.ref);
    } catch (failed) {
      onMoveFailed?.(switchFailedWords(wordsOf(failed), modelText(node)));
    }
  };

  const choose = (option: ModelOption) =>
    option.how === "restart"
      ? setAsking({ option, row: document.activeElement })
      : void pick(option);

  const stay = () => {
    (asking?.row as HTMLElement | null)?.focus();
    setAsking(null);
  };

  return (
    <PanelFrame
      id={id}
      who={node.name}
      firstControl='[data-model-row][tabindex="0"]'
      onClose={onClose}
    >
      <PanelView
        node={node}
        menu={menu}
        error={error}
        onRetry={() => {
          focusPanel(id);
          retry();
        }}
        savingLabel={savingLabel}
        failure={failure}
        activeRef={activeRef}
        onRowFocus={setFocusedRef}
        onPick={choose}
      />
      {asking && (
        <div className={styles.foot}>
          <ConfirmInPlace
            key={asking.option.ref}
            question={restartQuestion(node, asking.option.label)}
            armAfterMs={RESTART_ARM_MS}
            onYes={() => move(asking.option)}
            onNo={stay}
          />
        </div>
      )}
    </PanelFrame>
  );
}
