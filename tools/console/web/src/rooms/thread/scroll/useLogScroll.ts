// Keeps a thread's log where the reader expects it as messages come and go, and counts what
// arrived out of sight for the `↓ N new` pill. It only says when to look; settle holds the
// rule. src/scroll's useFollow can't do this: it takes any growth as new at the end, so an
// earlier page would count.
import { useCallback, useLayoutEffect, useRef, useState } from "react";
import type { RefObject } from "react";
import { newState, settle } from "./settle";
import type { LogScrollOptions, LogState } from "./settle";
import { watchLog } from "./watchLog";

export type { LogScrollOptions } from "./settle";

/**
 * Follows the log in `ref`, which must be attached by the render that first has a message.
 *
 * @returns The pill's count, and `toEnd`, which also moves focus to the log.
 */
export function useLogScroll(ref: RefObject<HTMLElement | null>, options: LogScrollOptions) {
  const [newCount, setNewCount] = useState(0);
  const state = useRef<LogState>(newState());
  const latest = useRef(options);
  const isFilled = options.messages !== null && options.messages.length > 0;

  const look = useCallback(() => {
    const { messages, startAt, unread } = latest.current;
    if (!messages?.length) {
      // An emptied thread fills afresh.
      state.current = newState();
      setNewCount(0);
      return;
    }
    const log = ref.current;
    if (!log) return;
    const change = settle(log, state.current, { messages, startAt, unread });
    if (change === "keep") return;
    if (change === "clear") setNewCount(0);
    else setNewCount((count) => ("set" in change ? change.set : count + change.add));
  }, [ref]);

  useLayoutEffect(() => {
    const log = ref.current;
    return log ? watchLog(log, look) : undefined;
  }, [ref, isFilled, look]);

  // No dependency list, on purpose: any render can move a row without changing a size (a
  // `Seen by` line going from one message to another), and no watcher would see that.
  useLayoutEffect(() => {
    latest.current = options;
    look();
  });

  const toEnd = useCallback(() => {
    const log = ref.current;
    if (!log) return;
    log.scrollTop = log.scrollHeight;
    log.focus({ preventScroll: true });
    look();
  }, [ref, look]);

  return { newCount: isFilled ? newCount : 0, toEnd };
}
