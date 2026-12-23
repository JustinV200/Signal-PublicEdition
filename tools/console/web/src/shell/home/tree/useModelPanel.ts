// Which model panel of Home's tree is open (one at a time). It closes when its agent leaves the
// tree, its subagent ends or the tree can't be read, and focus that went with it moves to the
// subagent's row or the `Agents` heading.
import { useEffect, useState } from "react";
import type { RefObject } from "react";
import type { AgentTree } from "../../../api";

/** Whether `id` is still an agent in the tree, or a subagent that is running. */
function isThere(tree: AgentTree | null, id: string): boolean {
  const agents = tree ? [...(tree.main ? [tree.main] : []), ...tree.managers] : [];
  const subs = agents.flatMap((agent) => agent.subagents);
  return (
    agents.some((agent) => agent.id === id) ||
    subs.some((sub) => sub.id === id && sub.state === "running")
  );
}

export function useModelPanel(
  tree: AgentTree | null,
  isUnreadable: boolean,
  rootRef: RefObject<HTMLDivElement | null>,
) {
  /** The agent's or subagent's id whose panel is open. */
  const [openModel, setOpenModel] = useState<string | null>(null);

  /** The panel that closed because what it was about went; a new object each time. */
  const [lost, setLost] = useState<{ id: string } | null>(null);

  // Adjusted while rendering, so the panel of something gone is never drawn.
  if (openModel !== null && (isUnreadable || !isThere(tree, openModel))) {
    setOpenModel(null);
    setLost({ id: openModel });
  }

  useEffect(() => {
    // Only focus that was lost with the panel: never pulled out of the message box.
    if (lost === null || document.activeElement !== document.body) return;
    const sub = `[data-sub-id="${CSS.escape(lost.id)}"]`;
    const row = rootRef.current?.querySelector<HTMLElement>(sub);
    (row ?? rootRef.current?.querySelector<HTMLElement>("h2"))?.focus();
  }, [lost, rootRef]);

  return { openModel, setOpenModel };
}
