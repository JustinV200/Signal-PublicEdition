// One group's save: runs it, and words a failure as "Couldn't save: … Still on X." The
// controls show the server's values, so a failed pick is already back where it was.
import { useState } from "react";
import { UnauthorizedError } from "../../api";
import { useStore } from "../../state";

export const failureWords = (failure: unknown): string =>
  (failure instanceof Error ? failure.message : String(failure)).replace(/\.$/, "");

/** `run(action, stillOn)` resolves true when the action saved. */
export function useSave() {
  const { dispatch } = useStore();
  const [problem, setProblem] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  const run = async (action: () => Promise<unknown>, stillOn?: string): Promise<boolean> => {
    setProblem(null);
    setIsSaving(true);
    try {
      await action();
      return true;
    } catch (failure) {
      if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      const still = stillOn ? ` Still on ${stillOn}.` : "";
      setProblem(`Couldn't save: ${failureWords(failure)}.${still}`);
      return false;
    } finally {
      setIsSaving(false);
    }
  };
  return { run, problem, isSaving };
}
