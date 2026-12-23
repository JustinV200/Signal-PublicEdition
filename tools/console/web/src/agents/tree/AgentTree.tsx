// The agent tree (spec 7.1-7.2, ds1 4.2): main, then a `Pinned` group (if any are pinned) and
// the other managers, each with its read-only subagents behind an `N subagents` toggle. A
// manager the daemon calls inactive says so in words. Clicking main or a manager targets it
// (the composer sends to it and the chat shows it) and tells the daemon it was opened. The
// daemon's order is used as is, but held while the pointer or focus is in the tree, so a row
// never moves under the cursor. A shell may pass `renderAfter` / `renderActions` to draw more
// under or beside a row, a `headerAction` beside the `Agents` title, and `onOpenSubagent` to
// make subagents buttons (Home). `isOrderHeld` holds the order too, while a model panel is open.
import { useRef } from "react";
import type { ReactNode } from "react";
import type { AgentNode, SubagentNode } from "../../api";
import { useStore } from "../../state";
import { useTicker } from "../../time";
import { useIsHeld, useSteadyOrder } from "../../ui";
import styles from "../agents.module.css";
import { AgentRow } from "./AgentRow";
import type { AgentRowProps } from "./AgentRow";
import treeStyles from "./tree.module.css";
import { useNoteOpened } from "./useNoteOpened";

/** How often `idle since today 09:12` re-reads the clock. */
const CLOCK_TICK_MS = 60_000;

export interface AgentTreeProps {
  renderAfter?: (node: AgentNode) => ReactNode;
  renderActions?: (node: AgentNode) => ReactNode;
  isModelInMeta?: boolean;
  renderSubActions?: (node: AgentNode, sub: SubagentNode) => ReactNode;
  /** Holds the order whether or not the pointer or focus is in the tree. */
  isOrderHeld?: boolean;
  /** Drawn beside the `Agents` title (Home's Close all inactive and Mark all read). */
  headerAction?: ReactNode;
  onOpenSubagent?: (agentId: string, sub: SubagentNode) => void;
  openSubagentId?: string | null;
}

/** The managers with these ids, in this order (an id that left the tree is skipped). */
function inOrder(ids: readonly string[], managers: readonly AgentNode[]): AgentNode[] {
  const byId = new Map(managers.map((node) => [node.id, node]));
  return ids.flatMap((id) => byId.get(id) ?? []);
}

/** The tree from the store; "No agents yet" until the daemon sends one. */
export function AgentTree({ headerAction, isOrderHeld = false, ...rowProps }: AgentTreeProps) {
  const { state, dispatch } = useStore();
  const { tree, target } = state.agents;
  const navRef = useRef<HTMLElement>(null);
  const isHeld = useIsHeld(navRef) || isOrderHeld;
  const note = useNoteOpened();
  const now = useTicker(CLOCK_TICK_MS);
  const managers = tree?.managers ?? [];
  const pinnedIds = useSteadyOrder(
    managers.filter((node) => node.pinned).map((node) => node.id),
    isHeld,
  );
  const otherIds = useSteadyOrder(
    managers.filter((node) => !node.pinned).map((node) => node.id),
    isHeld,
  );
  const shownId = target ?? tree?.main?.id ?? null;

  const row = (node: AgentNode) => {
    const props: AgentRowProps = {
      ...rowProps,
      node,
      now,
      isSelected: node.id === shownId,
      // Main is the default target, so picking it clears the target.
      onPick: () => {
        dispatch({ type: "target", agent: node.role === "main" ? null : node.id });
        note(node);
      },
    };
    return <AgentRow key={node.id} {...props} />;
  };
  const pinned = inOrder(pinnedIds, managers);
  const others = inOrder(otherIds, managers);

  return (
    <nav ref={navRef} className={styles.tree} aria-label="Agents">
      <div className={treeStyles.header}>
        {/* Takes focus when the agent whose model panel had it is closed. */}
        <h2 className={styles.eyebrow} tabIndex={-1}>
          Agents
        </h2>
        {headerAction}
      </div>
      {!tree?.main && managers.length === 0 && <p className={styles.empty}>No agents yet.</p>}
      {tree?.main && (
        <ul className={styles.treeList} aria-label="Main">
          {row(tree.main)}
        </ul>
      )}
      {pinned.length > 0 && (
        <>
          <h3 className={treeStyles.groupTitle}>Pinned</h3>
          <ul className={styles.treeList} aria-label="Pinned">
            {pinned.map(row)}
          </ul>
        </>
      )}
      {others.length > 0 && (
        <ul className={styles.treeList} aria-label="Managers">
          {others.map(row)}
        </ul>
      )}
    </nav>
  );
}
