// The rooms-wide settings (relays, typing, receipts, the remembered email), read once.
import { useEffect, useState } from "react";
import { UnauthorizedError } from "../../../../api/client";
import { getRoomsSettings } from "../../../../api/rooms";
import type { RoomsSettings } from "../../../../api/rooms";
import { readErrorOf } from "../../../../rooms";
import type { PartView } from "../../../../rooms";
import { useStore } from "../../../../state";

export function useRoomsSettings(): PartView<RoomsSettings> & { retry(): void } {
  const [view, setView] = useState<PartView<RoomsSettings>>({ data: null, error: null });
  const [attempt, setAttempt] = useState(0);
  const { dispatch } = useStore();

  useEffect(() => {
    let isStale = false;
    getRoomsSettings().then(
      (data) => {
        if (!isStale) setView({ data, error: null });
      },
      (error: unknown) => {
        if (error instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        else if (!isStale) setView((held) => ({ data: held.data, error: readErrorOf(error) }));
      },
    );
    return () => {
      isStale = true;
    };
  }, [attempt, dispatch]);

  return { ...view, retry: () => setAttempt((count) => count + 1) };
}
