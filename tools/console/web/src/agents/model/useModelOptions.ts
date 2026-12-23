// What the model menu offers one agent, read when its panel opens and again when the agent's
// model changes elsewhere. A reply that arrives after the panel closed is dropped. The old
// rows stay while it is read again, so focus isn't lost.
import { useCallback, useEffect, useState } from "react";
import { getModelMenu, UnauthorizedError } from "../../api";
import type { ModelMenu } from "../../api";
import { useStore } from "../../state";

export interface ModelOptions {
  menu: ModelMenu | null;
  /** The server's words for why it couldn't be read; null otherwise. */
  error: string | null;
  retry: () => void;
}

/** `wordsOf(error)`: the server's words for a failed request; a 401 signs the page out. */
export function useErrorWords(): (error: unknown) => string {
  const { dispatch } = useStore();
  return useCallback(
    (error) => {
      if (error instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      return error instanceof Error ? error.message : String(error);
    },
    [dispatch],
  );
}

/** The menu of `agentId`, whose model is `model` now. */
export function useModelOptions(agentId: string, model: string | null): ModelOptions {
  const wordsOf = useErrorWords();
  const [read, setRead] = useState<Omit<ModelOptions, "retry">>({ menu: null, error: null });
  const [tries, setTries] = useState(0);

  useEffect(() => {
    let isWanted = true;
    getModelMenu(agentId).then(
      (menu) => isWanted && setRead({ menu, error: null }),
      (error: unknown) => isWanted && setRead({ menu: null, error: wordsOf(error) }),
    );
    return () => {
      isWanted = false;
    };
  }, [agentId, model, tries, wordsOf]);

  const retry = useCallback(() => {
    setRead({ menu: null, error: null });
    setTries((count) => count + 1);
  }, []);
  return { ...read, retry };
}
