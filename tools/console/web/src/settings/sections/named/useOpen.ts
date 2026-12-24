// Open: asks for the manager's agent, then shows it on Home once the tree lists it. Going
// before that would leave the chat box pointed at main.
import { useEffect, useState } from "react";
import { openNamedManager } from "../../../api";
import { useStore } from "../../../state";

export interface Open {
  isOpening: boolean;
  /** Opened, waiting for the tree to list it. */
  isAwaited: boolean;
  problem: string | null;
  open: () => void;
}

export function useOpen(name: string): Open {
  const { state, dispatch } = useStore();
  const [isOpening, setIsOpening] = useState(false);
  const [agent, setAgent] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const isListed = state.agents.tree?.managers.some((node) => node.id === agent) ?? false;

  useEffect(() => {
    if (!agent || !isListed) return;
    dispatch({ type: "target", agent });
    dispatch({ type: "view", view: "home" });
  }, [agent, isListed, dispatch]);

  const open = () => {
    setIsOpening(true);
    setProblem(null);
    openNamedManager(name)
      .then(setAgent, (failure: unknown) =>
        setProblem(failure instanceof Error ? failure.message : String(failure)),
      )
      .finally(() => setIsOpening(false));
  };
  return { isOpening, isAwaited: agent !== null && !isListed, problem, open };
}
