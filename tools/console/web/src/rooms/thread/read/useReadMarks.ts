// Marks an open thread read up to the furthest message the reader has had on screen (U42 plan
// 3.6). Every message ends with a `data-end` element; one scrolled out of the log or out of the
// page counts as unseen.
import { useEffect, useRef } from "react";
import type { RefObject } from "react";
import { UnauthorizedError } from "../../../api/client";
import { markRead } from "../../../api/rooms";
import type { RoomMessage, ThreadName } from "../../../api/rooms";
import { useStore } from "../../../state";
import { isPageVisible } from "../../../ui";
import { createMarkSender } from "./markSender";

export interface ReadMarkOptions {
  room: string;
  thread: ThreadName;
  messages: readonly RoomMessage[];
  /** The thread's unread count; null when not known. */
  unread: number | null;
}

/** Sends read marks for the log in `ref`, which must be attached once there are messages. */
export function useReadMarks(ref: RefObject<HTMLElement | null>, options: ReadMarkOptions): void {
  const { room, thread, messages, unread } = options;
  const { dispatch } = useStore();
  const sender = useRef<ReturnType<typeof createMarkSender> | null>(null);

  // First, so the effects below find the sender of this room and thread.
  useEffect(() => {
    const made = createMarkSender({
      send: async (hash) => {
        try {
          const result = await markRead(room, thread, hash);
          if (result.kind !== "done") throw new Error("read mark not taken");
        } catch (error) {
          if (error instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
          throw error;
        }
      },
      canSend: () => isPageVisible() && document.hasFocus(),
    });
    sender.current = made;
    window.addEventListener("focus", made.flush);
    document.addEventListener("visibilitychange", made.flush);
    return () => {
      window.removeEventListener("focus", made.flush);
      document.removeEventListener("visibilitychange", made.flush);
      made.close();
    };
  }, [room, thread, dispatch]);

  useEffect(() => {
    const log = ref.current;
    if (!log) return;
    const visible = new Set<string>();
    // The console's chat bar covers the window's bottom; the frame keeps its height in
    // `--dock-lift` on the root element.
    const barPx = parseFloat(document.documentElement.style.getPropertyValue("--dock-lift")) || 0;
    // No root: what the log or the page clips counts as unseen.
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          const hash = (entry.target as HTMLElement).dataset.end ?? "";
          if (entry.isIntersecting) visible.add(hash);
          else visible.delete(hash);
        }
        sender.current?.show(messages, visible);
      },
      { rootMargin: `0px 0px -${barPx}px 0px` },
    );
    log.querySelectorAll("[data-end]").forEach((end) => observer.observe(end));
    return () => observer.disconnect();
  }, [ref, room, thread, messages]);

  useEffect(() => sender.current?.setUnread(unread), [room, thread, unread]);
}
