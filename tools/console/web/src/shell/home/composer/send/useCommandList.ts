// The agent's commands and skills for the open list: fetched each time a list
// opens (skills can be added any time, and no event says so), with the last good
// rows per agent kept so a reopen shows them at once while the refetch runs.
import { useCallback, useState } from "react";
import { getCommands, UnauthorizedError } from "../../../../api";
import type { CommandRow } from "../../../../api";
import { useStore } from "../../../../state";

export type CommandListStatus = "loading" | "error" | "ready";

export interface CommandList {
  rows: CommandRow[];
  status: CommandListStatus;
  error: string | null;
  reload(): void;
}

export const NO_AGENT_WORDS =
  "Main isn't running, so its skills and commands can't be read. Start it above.";
const NO_ROWS: CommandRow[] = [];

/** The rows for `agentId` (null: main isn't running, so there is nothing to read). */
export function useCommandList(agentId: string | null): CommandList {
  const { dispatch } = useStore();
  // The last good rows per agent, so a reopen shows them while the refetch runs.
  const [cache, setCache] = useState<Record<string, CommandRow[]>>({});
  const [failure, setFailure] = useState<{ agent: string | null; message: string } | null>(null);

  const reload = useCallback(() => {
    if (agentId === null) return;
    setFailure(null);
    getCommands(agentId).then(
      (rows) => {
        setCache((now) => ({ ...now, [agentId]: rows }));
        setFailure(null);
      },
      (problem: unknown) => {
        if (problem instanceof UnauthorizedError) return dispatch({ type: "auth", auth: "out" });
        const message = problem instanceof Error ? problem.message : String(problem);
        setFailure({ agent: agentId, message });
      },
    );
  }, [agentId, dispatch]);

  const rows = agentId === null ? undefined : cache[agentId];
  // A reply for another agent only lands in the cache, so it never shows here.
  const failed =
    agentId === null ? NO_AGENT_WORDS : failure?.agent === agentId ? failure.message : null;
  if (failed !== null) return { rows: rows ?? NO_ROWS, status: "error", error: failed, reload };
  return { rows: rows ?? NO_ROWS, status: rows ? "ready" : "loading", error: null, reload };
}
