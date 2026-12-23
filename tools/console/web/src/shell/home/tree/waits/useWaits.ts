// Home's agent waits: read from the scheduler's route on mount and every 15 s while the page is
// visible, grouped by agent. The daemon publishes nothing when a wait comes or goes, so this poll
// (plan decision 17) is how the tree learns of one. A failed read keeps the last good list and
// warns once per streak of failures.
import { useCallback, useEffect, useRef, useState } from "react";
import { getWaits } from "../../../../api/scheduler";
import type { Wait } from "../../../../api/scheduler";
import { usePageVisible } from "../../../../ui";

/** How often the waits are re-read while Home is showing. */
const WAITS_POLL_MS = 15_000;

/** Waits by agent id, and a way to read them again now. */
export function useWaits(): { byAgent: ReadonlyMap<string, Wait[]>; reload: () => void } {
  const [waits, setWaits] = useState<Wait[]>([]);
  const [tick, setTick] = useState(0);
  const isVisible = usePageVisible();
  const hasWarned = useRef(false);

  useEffect(() => {
    if (!isVisible) return;
    let isCurrent = true;
    const read = () =>
      getWaits().then(
        (next) => {
          if (!isCurrent) return;
          hasWarned.current = false;
          setWaits(next);
        },
        (error: unknown) => {
          if (isCurrent && !hasWarned.current)
            console.warn("Couldn't read the agents' waits:", error);
          hasWarned.current = true;
        },
      );
    void read();
    const timer = setInterval(() => void read(), WAITS_POLL_MS);
    return () => {
      isCurrent = false;
      clearInterval(timer);
    };
  }, [isVisible, tick]);

  const byAgent = new Map<string, Wait[]>();
  for (const wait of waits) byAgent.set(wait.agent, [...(byAgent.get(wait.agent) ?? []), wait]);
  const reload = useCallback(() => setTick((count) => count + 1), []);
  return { byAgent, reload };
}
