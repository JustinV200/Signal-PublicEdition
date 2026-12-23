// Shows one notice as a desktop notification. A click only brings the window up and opens the
// room: there are no action buttons and nothing is written.
import type { RoomNotice } from "../../../../api/rooms";
import type { RoomTabId } from "../nav";
import { noticeWords } from "./noticeWords";

export interface RaiseDeps {
  /** The browser's Notification; undefined where there is none. */
  Notify: typeof Notification | undefined;
  /** Whether the owner is looking at this room right now. */
  isOnScreen(room: string): boolean;
  open(room: string, tab?: RoomTabId): void;
}

/** Nothing without words or permission, or for the room in front of the owner. */
export function raise(notice: RoomNotice, { Notify, isOnScreen, open }: RaiseDeps): void {
  const words = noticeWords(notice);
  const { room, kind, thread } = notice;
  if (!words || !Notify || Notify.permission !== "granted" || isOnScreen(room)) return;
  try {
    const shown = new Notify(words.title, {
      body: words.body,
      // A newer one replaces the last of its kind in that room, also across two windows.
      tag: `rooms:${room}:${kind}`,
      silent: kind === "message",
    });
    shown.onclick = () => {
      window.focus();
      open(room, thread ?? undefined);
      shown.close();
    };
  } catch (error) {
    console.error("couldn't show a desktop notification", error);
  }
}
