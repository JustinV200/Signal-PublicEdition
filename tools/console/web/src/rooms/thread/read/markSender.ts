// When a read mark is sent: only while it can be seen, at most once a second, and a failed one
// may go again. No React, so it runs under fake timers; useReadMarks drives it.
import { nextMark } from "./nextMark";
import type { MarkInput } from "./nextMark";

const GAP_MS = 1000;

/** A mark sent, numbered in the order it went. */
interface Sent {
  order: number;
  hash: string | null;
}

export interface MarkSenderDeps {
  /** Rejects when the server didn't take the mark. */
  send(hash: string): Promise<unknown>;
  /** Whether the reader can be seeing the page now. */
  canSend(): boolean;
}

export function createMarkSender({ send, canSend }: MarkSenderDeps) {
  let messages: MarkInput["messages"] = [];
  let visible: ReadonlySet<string> = new Set();
  // The newest mark the server took, and those still on their way.
  let accepted: Sent = { order: 0, hash: null };
  let pending: Sent[] = [];
  let order = 0;
  let isLateWaiting = false;
  let unread = 0;
  let sentTime = -Infinity;
  let timer: ReturnType<typeof setTimeout> | undefined;

  /** The newest mark that was taken or may still be. A failed one drops out of this. */
  function lastSent(): string | null {
    const newest = pending.at(-1);
    return newest && newest.order > accepted.order ? newest.hash : accepted.hash;
  }

  function dispatch(hash: string): void {
    const sending: Sent = { order: ++order, hash };
    const claimedLate = isLateWaiting;
    pending.push(sending);
    isLateWaiting = false;
    sentTime = performance.now();
    const settle = () => (pending = pending.filter((one) => one !== sending));
    send(hash).then(
      () => {
        settle();
        if (sending.order > accepted.order) accepted = sending;
      },
      // Nothing is shown and nothing retries by itself: the next look at the thread sends it.
      () => {
        settle();
        isLateWaiting ||= claimedLate;
      },
    );
  }

  function flush(): void {
    if (timer !== undefined || !canSend()) return;
    const hash = nextMark({ messages, visible, lastSent: lastSent(), isLateWaiting });
    if (hash === null) return;
    // A clock that can't be set back: `Date.now` could hold marks for hours.
    const wait = sentTime + GAP_MS - performance.now();
    if (wait > 0) {
      timer = setTimeout(() => {
        timer = undefined;
        flush();
      }, wait);
      return;
    }
    dispatch(hash);
  }

  return {
    /** What is held and on screen now. */
    show(held: MarkInput["messages"], onScreen: ReadonlySet<string>): void {
      messages = held;
      visible = onScreen;
      flush();
    },
    /** The thread's unread count; a rise means a late message may need the mark again. */
    setUnread(count: number | null): void {
      const now = count ?? 0;
      if (now > unread) isLateWaiting = true;
      unread = now;
      flush();
    },
    /** Call when the page becomes visible or focused. */
    flush,
    close(): void {
      clearTimeout(timer);
      // Nothing is left to send, should anything still call in.
      [messages, visible] = [[], new Set()];
    },
  };
}
