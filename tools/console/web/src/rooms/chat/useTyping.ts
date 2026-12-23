// The hook on watchTyping.ts. It listens only while the line can be trusted, and forgets
// everyone when it stops, so nobody is shown typing after they stopped. Part of rooms/chat.
import { useEffect, useState } from "react";
import { useStore } from "../../state";
import { usePageVisible } from "../../ui";
import { NOBODY, watchTyping } from "./watchTyping";
import type { Typing } from "./watchTyping";

/**
 * Who is typing in `room`. Nobody while `canShow` is false, the page is hidden or the live
 * stream is down: a "stopped" could be missed in any of them.
 */
export function useTyping(room: string, you: string, canShow: boolean): Typing {
  const isVisible = usePageVisible();
  const isOnline = useStore().state.connection.status === "online";
  const isOn = canShow && isVisible && isOnline;
  const [held, setHeld] = useState<{ room: string; typing: Typing } | null>(null);
  const [saidAt] = useState(() => new Map<string, number>());

  useEffect(() => {
    if (!isOn) return;
    const stop = watchTyping({ room, you }, saidAt, (typing) => setHeld({ room, typing }));
    return () => {
      stop();
      setHeld(null);
    };
  }, [room, you, isOn, saidAt]);

  // By room, so one room's typers are never drawn for another, not even for one render.
  return isOn && held?.room === room ? held.typing : NOBODY;
}
