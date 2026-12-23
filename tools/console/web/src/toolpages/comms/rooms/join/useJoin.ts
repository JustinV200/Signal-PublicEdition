// Where one join stands: read on open, on a resync and a change of the room, and every 3 s
// while something can still happen by itself. A failed read keeps what was last read.
import { useCallback, useEffect, useState } from "react";
import { UnauthorizedError } from "../../../../api/client";
import { getJoin, subscribeRoomEvents, subscribeRoomResync } from "../../../../api/rooms";
import type { JoinStage, JoinState } from "../../../../api/rooms";
import { readErrorOf } from "../../../../rooms";
import type { ReadError } from "../../../../rooms";
import { useStore } from "../../../../state";
import { usePageVisible } from "../../../../ui";
import { createRounds } from "./summary";

const POLL_MS = 3000;
const POLLED: readonly JoinStage[] = ["requested", "syncing", "withdrawn"];

export interface JoinView {
  join: JoinState | null;
  error: ReadError | null;
  /** Takes a write's reply as the newest state. */
  set(join: JoinState): void;
  reload(): void;
}

export function useJoin(room: string): JoinView {
  const [held, setHeld] = useState<Pick<JoinView, "join" | "error">>({ join: null, error: null });
  const [rounds] = useState(createRounds);
  const isVisible = usePageVisible();
  const { dispatch } = useStore();

  const read = useCallback(() => {
    const ticket = rounds.start();
    getJoin(room).then(
      (join) => {
        if (rounds.take(ticket)) setHeld({ join, error: null });
      },
      (failure: unknown) => {
        if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        else if (rounds.take(ticket)) {
          setHeld((last) => ({ join: last.join, error: readErrorOf(failure) }));
        }
      },
    );
  }, [room, rounds, dispatch]);

  useEffect(() => {
    read();
    const offEvents = subscribeRoomEvents((event) => {
      if (event.type === "room.changed" && event.data.room === room) read();
    });
    const offResync = subscribeRoomResync(read);
    return () => {
      offEvents();
      offResync();
    };
  }, [room, read]);

  const isPolled = held.join !== null && POLLED.includes(held.join.stage);
  useEffect(() => {
    if (!isPolled || !isVisible) return;
    const timer = setInterval(read, POLL_MS);
    return () => clearInterval(timer);
  }, [isPolled, isVisible, read]);

  const set = useCallback(
    (join: JoinState) => {
      rounds.next();
      setHeld({ join, error: null });
    },
    [rounds],
  );
  const reload = useCallback(() => {
    rounds.next();
    read();
  }, [rounds, read]);
  return { ...held, set, reload };
}
