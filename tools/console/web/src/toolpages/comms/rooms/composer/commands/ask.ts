// A yes-or-no question as a promise: the command waits while the page asks. One question is
// answered once, so a second Yes does nothing.

export interface Ask {
  /** Opens the question. @returns the answer. */
  open(): Promise<boolean>;
  /** Answers the open question and closes it; nothing when none is open. */
  answer(yes: boolean): void;
}

/** @param onChange told when the question opens and closes. */
export function createAsk(onChange: (isOpen: boolean) => void): Ask {
  let resolve: ((yes: boolean) => void) | null = null;
  const answer = (yes: boolean) => {
    const waiting = resolve;
    if (!waiting) return;
    resolve = null;
    onChange(false);
    waiting(yes);
  };
  return {
    open: () => {
      // An older question is never left waiting: its box would stay locked.
      answer(false);
      return new Promise<boolean>((done) => {
        resolve = done;
        onChange(true);
      });
    },
    answer,
  };
}
