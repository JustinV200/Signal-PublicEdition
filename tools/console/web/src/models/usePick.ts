// A pick from the server's fixed lists (POST /api/models): the ceiling and Main's next
// session. The new state comes back on the event stream.
import { useState } from "react";
import { pickModel, UnauthorizedError } from "../api";
import type { ModelField, ModelTarget } from "../api";
import { useStore } from "../state";

const SAVING_REASON = "saving the last pick";

export function usePick() {
  const { dispatch } = useStore();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const send = async (target: ModelTarget, field: ModelField, index: number) => {
    setBusy(true);
    setProblem(null);
    try {
      await pickModel(target, field, index);
    } catch (failure) {
      if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      setProblem(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setBusy(false);
    }
  };
  return {
    pick: (target: ModelTarget, field: ModelField, index: number) =>
      void send(target, field, index),
    problem,
    savingReason: busy ? SAVING_REASON : undefined,
  };
}
