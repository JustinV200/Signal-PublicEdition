// When a thread's reads run: one at a time, asks made meanwhile joined into one more, and the
// delays before an ask. It knows nothing of what a read does.

/** `replace` covers `join`; `earlier` is `Show earlier`. */
export type ReadAsk = "replace" | "earlier" | "join";

/** Which goes first. `earlier` before `join`, or a busy thread would never let it run. */
const ORDER: readonly ReadAsk[] = ["replace", "earlier", "join"];

export function createReadQueue(run: (ask: ReadAsk) => Promise<void>) {
  const waiting = new Set<ReadAsk>();
  const timers = new Map<string, ReturnType<typeof setTimeout>>();
  let isRunning = false;
  let isClosed = false;

  async function pump(): Promise<void> {
    if (isRunning) return;
    isRunning = true;
    try {
      while (!isClosed) {
        const ask = ORDER.find((one) => waiting.has(one));
        if (!ask) break;
        waiting.delete(ask);
        if (ask === "replace") waiting.delete("join");
        await run(ask);
      }
    } finally {
      isRunning = false;
    }
  }

  function now(ask: ReadAsk): void {
    waiting.add(ask);
    void pump();
  }

  /**
   * Asks in `ms`. A timer of the same `name` that is already pending isn't reset.
   *
   * @param isReady Asked when the time is up; false waits `ms` again.
   * @returns False when one was pending, so nothing new was set.
   */
  function later(
    name: string,
    ms: number,
    ask: ReadAsk,
    isReady: () => boolean = () => true,
  ): boolean {
    if (isClosed || timers.has(name)) return false;
    const fire = () => {
      timers.delete(name);
      if (isReady()) now(ask);
      else later(name, ms, ask, isReady);
    };
    timers.set(name, setTimeout(fire, ms));
    return true;
  }

  function cancel(name: string): void {
    clearTimeout(timers.get(name));
    timers.delete(name);
  }

  return {
    now,
    later,
    cancel,
    /** Nothing runs after this; a read already under way finishes by itself. */
    close(): void {
      isClosed = true;
      [...timers.keys()].forEach(cancel);
      waiting.clear();
    },
  };
}
