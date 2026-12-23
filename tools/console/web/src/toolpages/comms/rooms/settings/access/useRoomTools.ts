// This PC's tool names, read when the list is first shown and again on `retry`.
import { useEffect, useState } from "react";
import { UnauthorizedError } from "../../../../../api/client";
import { getRoomTools } from "../../../../../api/rooms";
import type { RoomTools } from "../../../../../api/rooms";
import { useStore } from "../../../../../state";

export interface ToolList {
  /** Null while reading and after a failed read. */
  value: RoomTools | null;
  isFailed: boolean;
  retry(): void;
}

export function useRoomTools(): ToolList {
  const [value, setValue] = useState<RoomTools | null>(null);
  const [isFailed, setIsFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const { dispatch } = useStore();
  useEffect(() => {
    let isCurrent = true;
    getRoomTools().then(
      (tools) => isCurrent && setValue(tools),
      (failure: unknown) => {
        if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        else if (isCurrent) setIsFailed(true);
      },
    );
    return () => {
      isCurrent = false;
    };
  }, [attempt, dispatch]);
  return {
    value,
    isFailed,
    retry() {
      setIsFailed(false);
      setAttempt((count) => count + 1);
    },
  };
}
