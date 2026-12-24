// One named manager in the list: what it is, how its agent is doing, and Open, Edit, Delete.
import { useRef, useState } from "react";
import { agentLook } from "../../../agents";
import { deleteNamedManager } from "../../../api";
import type { Catalog, NamedManager } from "../../../api";
import { useStore } from "../../../state";
import { Button, ConfirmInPlace, Mark, StateTag } from "../../../ui";
import { useFocusAfter } from "./focusBack";
import styles from "./named.module.css";
import { useOpen } from "./useOpen";
import { deleteQuestion, firstLine, folderWords, nowOnWords, startsOnWords } from "./words";

interface ManagerRowProps {
  manager: NamedManager;
  catalog: Catalog | null;
  /** The model ceiling; null for none or not read. */
  ceiling: string | null;
  /** Why Edit is off: another form is open. */
  editOff: string | undefined;
  onEdit: () => void;
  /** It is deleted; `row` is its element, still on the page. */
  onDeleted: (row: HTMLElement | null) => void;
}

export function ManagerRow({
  manager,
  catalog,
  ceiling,
  editOff,
  onEdit,
  onDeleted,
}: ManagerRowProps) {
  const { id, name, repo, instructions } = manager;
  const tree = useStore().state.agents.tree;
  const node = tree?.managers.find((agent) => agent.named === id) ?? null;
  const look = node && agentLook(node);
  const nowOn = nowOnWords(manager, node);
  const opening = useOpen(name);
  const [isAsking, setIsAsking] = useState(false);
  const rowRef = useRef<HTMLLIElement>(null);
  const openRef = useRef<HTMLSpanElement>(null);
  useFocusAfter(opening.isOpening, openRef);
  const [deleteProblem, setDeleteProblem] = useState<string | null>(null);

  const remove = async () => {
    setDeleteProblem(null);
    try {
      await deleteNamedManager(id);
      onDeleted(rowRef.current);
    } catch (failure) {
      setDeleteProblem(failure instanceof Error ? failure.message : String(failure));
    }
    setIsAsking(false);
  };
  const problems = [
    opening.problem && `Couldn't open it: ${opening.problem}`,
    deleteProblem && `Not deleted: ${deleteProblem}`,
  ].filter(Boolean);

  return (
    <li ref={rowRef} className={styles.row}>
      <div className={styles.about}>
        <div className={styles.title}>
          <h3 className={styles.name}>{name}</h3>
          {look && <StateTag shape={look.shape} word={look.word} />}
          {nowOn && <span className={styles.nowOn}>{nowOn}</span>}
        </div>
        <p className={styles.facts}>
          {startsOnWords(manager.model, catalog, ceiling)} ·{" "}
          <span title={repo ?? undefined}>{folderWords(repo, node !== null)}</span>
        </p>
        <p className={styles.first} title={instructions || undefined}>
          {firstLine(instructions)}
        </p>
      </div>
      <div className={isAsking ? styles.asking : styles.acts}>
        {isAsking ? (
          <ConfirmInPlace
            question={deleteQuestion(name, node !== null)}
            onYes={remove}
            onNo={() => setIsAsking(false)}
          />
        ) : (
          <>
            <span ref={openRef}>
              <Button pending={opening.isOpening} ariaLabel={`Open ${name}`} onClick={opening.open}>
                Open
              </Button>
            </span>
            <span data-opener={id}>
              <Button ariaLabel={`Edit ${name}`} offReason={editOff} onClick={onEdit}>
                Edit
              </Button>
            </span>
            <Button ariaLabel={`Delete ${name}`} onClick={() => setIsAsking(true)}>
              Delete
            </Button>
          </>
        )}
      </div>
      {opening.isAwaited && (
        <p className={styles.facts} role="status">
          Opened. It shows on Home as soon as the agent list has it.
        </p>
      )}
      {problems.map((problem) => (
        <p key={problem} className={styles.problem} role="alert">
          <Mark shape="cross" /> {problem}
        </p>
      ))}
    </li>
  );
}
