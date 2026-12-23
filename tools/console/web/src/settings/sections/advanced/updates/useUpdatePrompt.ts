// Reads the Hand to Claude message (GET /api/updates/prompt) while the card
// needs it: only while the state needs Claude (a failed update or undo keeps
// OutputLog's own log-based hand-off). The server builds it (the clashing
// paths, the sha to undo to), so the page only carries it. `refreshKey` re-reads it when the status changes.
import { useEffect, useState } from "react";
import { getUpdatePrompt } from "../../../../api";

interface PromptRead {
  prompt: string | null;
  error: string | null;
}

/** The prompt, or why it couldn't be read; both null while not needed or still loading. */
export function useUpdatePrompt(isNeeded: boolean, refreshKey: string | null): PromptRead {
  const [read, setRead] = useState<PromptRead>({ prompt: null, error: null });

  useEffect(() => {
    if (!isNeeded) return;
    let cancelled = false;
    getUpdatePrompt()
      .then((prompt) => !cancelled && setRead({ prompt, error: null }))
      .catch((failure: unknown) => {
        if (cancelled) return;
        const error = failure instanceof Error ? failure.message : String(failure);
        setRead({ prompt: null, error });
      });
    return () => {
      cancelled = true;
    };
  }, [isNeeded, refreshKey]);

  return isNeeded ? read : { prompt: null, error: null };
}
