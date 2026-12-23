// One rule for live values: what arrives by event while a read is in flight is newer than
// that read's reply, so it is applied again over it. Both stores (room, list) use this.

/** One per piece of state that is both read and patched by events. */
export function createLiveOverReads<S>() {
  const inFlight = new Set<Map<string, (state: S) => S>>();
  return {
    /** An event's snapshot, under what it replaces (a later one with the same key wins). */
    note(key: string, apply: (state: S) => S): void {
      for (const noted of inFlight) noted.set(key, apply);
    },
    /**
     * Call as a read is sent. Call the result once when it ends: with the reply, to get it
     * back with the newer values on it, or with null for a read that failed.
     */
    start() {
      const noted = new Map<string, (state: S) => S>();
      inFlight.add(noted);
      return <R extends S | null>(reply: R): R => {
        inFlight.delete(noted);
        if (reply === null) return reply;
        return [...noted.values()].reduce<S>((state, apply) => apply(state), reply) as R;
      };
    },
  };
}
