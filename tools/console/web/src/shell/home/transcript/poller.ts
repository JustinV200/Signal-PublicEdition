// The transcript's live polling, apart from React: one read at a time, every `ms` while the
// subagent runs, plus one last read after it stops (what it wrote at the very end).
// Pure timers, so it is tested with fake ones.

export interface Poller {
  /** Cancels the next read; one already running finishes but schedules nothing. */
  stop: () => void;
}

/**
 * Starts polling when `isRunning()` is true now. Each round reads once, then goes again after
 * `ms` if the subagent was running when the round started; so the round that finds it stopped
 * is the one last read.
 *
 * @param poll One read; a rejection must be handled by the caller (rounds go on regardless).
 * @param isRunning Whether the subagent runs now (read again each round).
 * @param ms Time between rounds.
 */
export function startPoller(
  poll: () => Promise<void>,
  isRunning: () => boolean,
  ms: number,
): Poller {
  let timer: ReturnType<typeof setTimeout> | undefined;
  let isStopped = false;
  const round = async () => {
    const wasRunning = isRunning();
    try {
      await poll();
    } finally {
      if (!isStopped && wasRunning) timer = setTimeout(() => void round(), ms);
    }
  };
  if (isRunning()) timer = setTimeout(() => void round(), ms);
  return {
    stop: () => {
      isStopped = true;
      clearTimeout(timer);
    },
  };
}
