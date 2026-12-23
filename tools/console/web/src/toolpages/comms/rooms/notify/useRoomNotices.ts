// Listens for `room.notice` for as long as the shell is mounted, on every page.
import { useEffect } from "react";
import { subscribeRoomEvents } from "../../../../api/rooms";
import { useStore } from "../../../../state";
import { openRoom, shownRoom } from "../nav";
import { raise } from "./raise";

const isOnScreen = (room: string) =>
  document.visibilityState === "visible" && document.hasFocus() && shownRoom() === room;

/** Mounted once, in the shell. */
export function useRoomNotices(): void {
  const { dispatch } = useStore();
  useEffect(
    () =>
      subscribeRoomEvents((event) => {
        if (event.type !== "room.notice") return;
        raise(event.data, {
          Notify: window.Notification,
          isOnScreen,
          // Drafts are kept outside the pages, so moving loses nothing typed.
          open: (room, tab) => {
            dispatch({ type: "openTool", tool: "rooms" });
            openRoom(room, { tab });
          },
        });
      }),
    [dispatch],
  );
}
