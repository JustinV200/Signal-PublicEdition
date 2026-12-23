// An agent's read-only subagents behind a disclosure button (shared by the agent tree on
// Home and the phone, and the Agents page's manager rows). Collapsed by default, each
// agent's choice kept in localStorage (`state/prefs` openSubagents). The list is always
// rendered (hidden while closed) so `aria-controls` resolves; the count is in words, the
// caret only repeats it.
import { useId, useState } from "react";
import type { ReactNode } from "react";
import { loadOpenSubagents, setSubagentsOpen } from "../../state";
import { Mark } from "../../ui";
import styles from "./fold.module.css";

interface SubagentFoldProps {
  /** The agent whose subagents these are; its id keys the saved choice. */
  agentId: string;
  /** Its name, for the button's and the list's accessible names. */
  agentName: string;
  /** How many subagents; 0 renders nothing. */
  count: number;
  /** The page's own classes: the button's placement and the list's look. */
  buttonClassName?: string;
  listClassName: string;
  /** The `<li>` rows. */
  children: ReactNode;
}

/** `3 subagents`, `1 subagent`. */
export function subagentCountWords(count: number): string {
  return `${count} ${count === 1 ? "subagent" : "subagents"}`;
}

/** The toggle and the list, or nothing when there are no subagents. */
export function SubagentFold({
  agentId,
  agentName,
  count,
  buttonClassName,
  listClassName,
  children,
}: SubagentFoldProps): ReactNode {
  const listId = useId();
  const [isOpen, setIsOpen] = useState(() => loadOpenSubagents().includes(agentId));
  if (count === 0) return null;

  const toggle = () => {
    setIsOpen(!isOpen);
    setSubagentsOpen(agentId, !isOpen);
  };
  const words = subagentCountWords(count);
  // A plain text button, not ui/Button (that is for bordered actions).
  return (
    <>
      <button
        type="button"
        className={`${styles.toggle} ${buttonClassName ?? ""}`}
        aria-expanded={isOpen}
        aria-controls={listId}
        // Starts with the visible words (label-in-name) and names the agent, since every
        // manager has the same `N subagents` button.
        aria-label={`${words} under ${agentName}`}
        title={isOpen ? "Hide subagents" : "Show subagents"}
        onClick={toggle}
      >
        <span className={styles.caret} aria-hidden="true">
          <Mark shape="triangle" />
        </span>
        <span className={styles.words}>{words}</span>
      </button>
      <ul
        id={listId}
        className={`${styles.list} ${listClassName}`}
        aria-label={`${agentName}'s subagents`}
        hidden={!isOpen}
      >
        {children}
      </ul>
    </>
  );
}
