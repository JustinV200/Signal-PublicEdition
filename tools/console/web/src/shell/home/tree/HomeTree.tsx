// Home's agent tree (ds1 4.2): the shared AgentTree (main, a Pinned group, then the other
// managers; clicking a row shows it in the sheet), with the list's states in sentences before
// there are rows to show: reading, no agents yet, and can't read (the console server or the
// sessions daemon isn't answering). Picking an agent also moves focus to the composer, so the
// next keystroke is the message (opening its subagents, Pin or Close doesn't). Its subagents are
// buttons that open a read-only transcript (`transcript/`); picking an agent row closes it. Every row and
// running subagent has a model button (agents/model), one panel open at a time. Each manager row
// has Pin and Close, and the header has Mark all read and Close all inactive. Keys: Alt+P pins
// or unpins and Delete asks to close the manager whose row has focus. Each agent's waits sit
// under its row (waits/). The header also has New manager (`../start/`), which stays with the
// state sentences too, so an open start isn't hidden when the daemon drops. Throttled mode's
// switch sits under the list, and stays in view while the list scrolls (`throttled/`).
import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent, MouseEvent } from "react";
import { AgentTree } from "../../../agents";
import type { AgentTreeProps } from "../../../agents";
import {
  isSwitching,
  ModelButton,
  ModelPanel,
  modelText,
  SubagentPanel,
  SwitchLine,
  SWITCHING_WORDS,
} from "../../../agents/model";
import type { AgentNode, SubagentNode } from "../../../api";
import { focusInput } from "../../../input";
import { findAgent, treeUnreadTotal, useStore } from "../../../state";
import { ThrottledControl } from "../../../throttled";
import { NewManager } from "../start";
import { CloseControl } from "./close/CloseControl";
import { CloseInactive } from "./close/CloseInactive";
import { MarkAllRead } from "./MarkAllRead";
import { PinControl } from "./PinControl";
import { agentIdOf, findCloseButton, findPinButton } from "./rowControls";
import styles from "./tree.module.css";
import { treeWords } from "./treeWords";
import { useModelPanel } from "./useModelPanel";
import { useWaits } from "./waits/useWaits";
import { WaitList } from "./waits/WaitList";

/** A pin that just moved a row to the other group, whose Pin button should get focus back. */
interface PinFocus {
  id: string;
  isPinned: boolean;
}

/** What Home passes: how a subagent opens its transcript, and what a picked agent row also does. */
export type HomeTreeProps = Pick<AgentTreeProps, "onOpenSubagent" | "openSubagentId"> & {
  /** Runs when an agent row (main or a manager) is picked, e.g. to close an open transcript. */
  onShowAgent?: () => void;
};

/** The tree, or its state in words. */
export function HomeTree({ onOpenSubagent, openSubagentId, onShowAgent }: HomeTreeProps) {
  const { state, dispatch } = useStore();
  const words = treeWords(state);
  const { byAgent, reload } = useWaits();
  const wrapRef = useRef<HTMLDivElement>(null);
  const [pinFocus, setPinFocus] = useState<PinFocus | null>(null);
  const { tree } = state.agents;
  const { openModel, setOpenModel } = useModelPanel(tree, words !== null, wrapRef);
  // A move to another source the daemon didn't answer, by agent; opening its menu clears it.
  const [unmoved, setUnmoved] = useState<Record<string, string>>({});

  // A pin moves the row to the other group, which remounts its buttons and drops keyboard
  // focus; once the tree shows the move, put focus back on the row's Pin (only if it was lost).
  useEffect(() => {
    const node = pinFocus && findAgent(tree, pinFocus.id);
    if (!pinFocus || !node || node.pinned !== pinFocus.isPinned || !wrapRef.current) return;
    setPinFocus(null);
    if (document.activeElement === document.body || document.activeElement === null)
      findPinButton(wrapRef.current, pinFocus.id)?.focus();
  }, [tree, pinFocus]);

  // A pick (an agent row's button) leaves focus in the composer; every other button here
  // (subagents toggle, Pin, Close, the header's) keeps focus, since it picks nothing.
  const onClick = (event: MouseEvent<HTMLDivElement>) => {
    if (!(event.target as HTMLElement).closest('[data-row="agent"]')) return;
    onShowAgent?.();
    focusInput();
  };

  // Alt+P and Delete press the Pin or Close button of the row that has focus. Not inside a
  // confirm (its own keys answer there). Stopped before the composer's "any key" listener.
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const agentId = agentIdOf(event.target);
    const root = wrapRef.current;
    if (!agentId || !root || (event.target as Element).closest('[role="group"]')) return;
    const isPin = event.altKey && event.code === "KeyP";
    const isClose = event.key === "Delete" && !event.altKey && !event.ctrlKey && !event.metaKey;
    const button = isPin
      ? findPinButton(root, agentId)
      : isClose
        ? findCloseButton(root, agentId)
        : null;
    if (!button) return;
    event.preventDefault();
    event.stopPropagation();
    event.nativeEvent.stopPropagation();
    button.click();
  };

  const newManager = (
    <NewManager
      onOpen={(agent) => {
        dispatch({ type: "target", agent });
        onShowAgent?.();
        focusInput();
      }}
    />
  );

  const throttled = (
    <div className={styles.throttled}>
      <ThrottledControl />
    </div>
  );

  const toggleModel = (id: string) => (isOpen: boolean) => {
    if (isOpen) setUnmoved((all) => ({ ...all, [id]: "" }));
    setOpenModel(isOpen ? id : null);
  };

  // Main's line holds only its model button; a manager's also Pin and Close.
  const agentActions = (node: AgentNode) => (
    <div className={styles.actions}>
      <ModelButton
        label={modelText(node)}
        who={node.name}
        isOpen={openModel === node.id}
        onOpenChange={toggleModel(node.id)}
        offReason={isSwitching(node) ? SWITCHING_WORDS : undefined}
        panel={(id, close) => (
          <ModelPanel
            id={id}
            node={node}
            onClose={close}
            onMoveFailed={(words) => setUnmoved((all) => ({ ...all, [node.id]: words }))}
          />
        )}
      >
        {node.role !== "main" && (
          <>
            <PinControl
              node={node}
              // The row moves to the other group, so its panel would open afresh and take focus.
              onChanged={(id, isPinned) => {
                setOpenModel(null);
                setPinFocus({ id, isPinned });
              }}
            />
            <CloseControl node={node} />
          </>
        )}
        <SwitchLine node={node} failure={unmoved[node.id]} />
      </ModelButton>
    </div>
  );

  const subActions = (node: AgentNode, sub: SubagentNode) => (
    <div className={styles.actions}>
      <ModelButton
        label={modelText(sub)}
        who={sub.description || sub.kind}
        isOpen={openModel === sub.id}
        onOpenChange={toggleModel(sub.id)}
        panel={(id, close) => <SubagentPanel id={id} parent={node} sub={sub} onClose={close} />}
      />
    </div>
  );

  if (words) {
    return (
      <nav className={styles.tree} aria-label="Agents">
        <div className={styles.words}>
          <h2 className={styles.eyebrow}>Agents</h2>
          <p className={styles.note} role="status">
            {words}
          </p>
          <div className={styles.headerActions}>{newManager}</div>
        </div>
        {throttled}
      </nav>
    );
  }
  return (
    // The click and keys only move focus or press a row's own button; those do the work.
    <div ref={wrapRef} className={styles.tree} onClick={onClick} onKeyDown={onKeyDown}>
      <AgentTree
        onOpenSubagent={onOpenSubagent}
        openSubagentId={openSubagentId}
        headerAction={
          <div className={styles.headerActions}>
            {newManager}
            <MarkAllRead total={treeUnreadTotal(tree)} />
            <CloseInactive managers={tree?.managers ?? []} />
          </div>
        }
        isModelInMeta={false}
        isOrderHeld={openModel !== null}
        renderActions={agentActions}
        renderSubActions={subActions}
        renderAfter={(node) => (
          <WaitList
            waits={byAgent.get(node.id) ?? []}
            agentName={node.role === "main" ? "Main" : node.name}
            onChanged={reload}
          />
        )}
      />
      {throttled}
    </div>
  );
}
