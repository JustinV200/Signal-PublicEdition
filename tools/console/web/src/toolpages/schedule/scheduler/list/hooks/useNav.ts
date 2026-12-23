// Where a row's links go: an agent in Home, the brief, Settings > Tools. They change the shell's
// view through the store, so the page needs no route of its own.
import { useStore } from "../../../../../state";

const MAIN_ID = "main";

export interface Nav {
  /** Shows `agentId` in Home's chat (null or Main's id: Main). */
  openAgent: (agentId: string | null) => void;
  openBrief: () => void;
  openSettings: () => void;
}

/** The navigation actions for a row. */
export function useNav(): Nav {
  const { state, dispatch } = useStore();
  const mainId = state.agents.tree?.main?.id ?? null;
  return {
    openAgent: (agentId) => {
      const isMain = agentId === null || agentId === MAIN_ID || agentId === mainId;
      dispatch({ type: "target", agent: isMain ? null : agentId });
      dispatch({ type: "view", view: "home" });
    },
    openBrief: () => dispatch({ type: "openTool", tool: "brief" }),
    openSettings: () => dispatch({ type: "view", view: "system" }),
  };
}
