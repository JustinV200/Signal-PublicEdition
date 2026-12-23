// Reads the files again while some are still on their way. The daemon announces a new file, not
// every step of this PC fetching it.
import { useEffect } from "react";
import { refreshRoom } from "../../../../rooms";
import type { RoomFile } from "../../../../api/rooms";
import { usePageVisible } from "../../../../ui";

const SYNCING_MS = 3_000;
/** Nothing is coming right now (nobody online has it), so ask less often. */
const WAITING_MS = 10_000;

/** How long until the next read; null when every file is here. */
export function pollDelay(rows: readonly RoomFile[]): number | null {
  if (rows.some((row) => row.state === "syncing")) return SYNCING_MS;
  return rows.some((row) => row.state === "waiting") ? WAITING_MS : null;
}

/**
 * @param delayMs From `pollDelay`.
 * @param reply The part's view; a new one starts the next wait, so two reads never wait at once.
 */
export function useFilePoll(room: string, delayMs: number | null, reply: unknown): void {
  const isVisible = usePageVisible();
  useEffect(() => {
    if (!isVisible || delayMs === null) return;
    const timer = setTimeout(() => refreshRoom(room, ["files"]), delayMs);
    return () => clearTimeout(timer);
  }, [room, delayMs, isVisible, reply]);
}
