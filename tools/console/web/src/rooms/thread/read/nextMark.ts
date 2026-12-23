// Which message to mark a thread read up to (U42 plan 3.6). The server takes a mark as "read
// up to here", and only a message with text has an event, so nothing else is ever sent.

export interface MarkInput {
  /** The held messages, in the thread's order. */
  messages: readonly { hash: string; mine: boolean; text: string | null }[];
  /** Those whose end is on screen. */
  visible: ReadonlySet<string>;
  lastSent: string | null;
  /** `unread` rose: a late message may sit above the last one sent. */
  isLateWaiting: boolean;
}

/** The hash to send now, or null. */
export function nextMark(input: MarkInput): string | null {
  const { messages, visible, lastSent, isLateWaiting } = input;
  // Only further down than the last one: the daemon never moves a mark back, so an older one is a
  // wasted call. A mark that is no longer held counts as above everything.
  const sentAt = messages.findIndex((one) => one.hash === lastSent);
  for (let at = messages.length - 1; at > sentAt; at -= 1) {
    const { hash, mine, text } = messages[at];
    if (!mine && text && visible.has(hash)) return hash;
  }
  // Nothing further down: the same mark again reaches the late message.
  return isLateWaiting && lastSent !== null && visible.has(lastSent) ? lastSent : null;
}
