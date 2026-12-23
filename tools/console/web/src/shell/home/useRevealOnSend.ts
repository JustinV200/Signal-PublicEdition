// Scrolls a Home scroller to its end after each local send. Home runs it on the body and the
// log (two nested scrollers), so the sent message and the reply that follows are in view even
// with the pinned stack above the log squeezing it.
import { useLayoutEffect, useRef } from "react";
import type { RefObject } from "react";
import type { LocalMessage } from "../../state";
import { newestSendKey } from "./newestSendKey";

/**
 * Jumps `bodyRef` to its end when a new local send appears in `messages`, as soon as the send
 * is made (not when the server accepts it, so a failed send is in view too). The first run
 * only records the key, so opening Home never jumps past the cards.
 * @param bodyRef The scrolling element.
 * @param messages Every message the store holds.
 */
export function useRevealOnSend(
  bodyRef: RefObject<HTMLElement | null>,
  messages: readonly LocalMessage[],
): void {
  const sentId = newestSendKey(messages);
  // `undefined` until the first run, so that run is skipped.
  const lastId = useRef<string | null | undefined>(undefined);
  useLayoutEffect(() => {
    const body = bodyRef.current;
    const isNewSend = lastId.current !== undefined && sentId !== null && sentId !== lastId.current;
    lastId.current = sentId;
    if (isNewSend && body) body.scrollTop = body.scrollHeight;
  }, [bodyRef, sentId]);
}
