// The lease that makes the console poll an open room closely (contract part 7): sent on open
// and while the page is visible. Losing it only slows things down.
import { useEffect } from "react";
import { UnauthorizedError } from "../../../api/client";
import { watchRoom } from "../../../api/rooms";
import { useStore } from "../../../state";
import { usePageVisible } from "../../../ui";

const RENEW_MS = 20_000;

/** Holds the lease on `room`; nothing for null. */
export function useRoomWatch(room: string | null): void {
  const isVisible = usePageVisible();
  const { dispatch } = useStore();
  useEffect(() => {
    if (!room || !isVisible) return;
    const watch = () => {
      watchRoom(room).catch((error: unknown) => {
        // Any other failure is ignored: the next renewal tries again.
        if (error instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      });
    };
    watch();
    const timer = setInterval(watch, RENEW_MS);
    return () => clearInterval(timer);
  }, [room, isVisible, dispatch]);
}
