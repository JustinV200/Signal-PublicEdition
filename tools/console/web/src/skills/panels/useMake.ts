// The Make one with Claude panel's state (ds2 5): Start posts the idea; the run itself
// shows as a Making row from the agent tree, and its outcome as a note in Home's feed.
import { useState } from "react";
import { makeSkill } from "../../api";

/** The panel's idea, busy flag and refusal; `onStarted` runs once main has the idea. */
export function useMake(onStarted: () => void) {
  const [idea, setIdea] = useState("");
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState("");

  const start = async () => {
    if (!idea.trim() || isBusy) return;
    setIsBusy(true);
    setError("");
    try {
      await makeSkill(idea.trim());
      setIdea("");
      onStarted();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setIsBusy(false);
    }
  };

  return {
    idea,
    isBusy,
    error,
    setIdea: (text: string) => {
      setIdea(text);
      setError("");
    },
    start: () => void start(),
  };
}
