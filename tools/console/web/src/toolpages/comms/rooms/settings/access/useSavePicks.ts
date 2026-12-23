// Saving the tool picks: up to two calls from one click, the removal first. An addition may
// wait for the desktop dialog and a removal must not wait with it, so they never share a call.
import { useState } from "react";
import { setAccess } from "../../../../../api/rooms";
import type { AccessChange, RoomAccess } from "../../../../../api/rooms";
import { createHeldStore, refreshRoom, useRoomAction } from "../../../../../rooms";
import { NO_CHANGE, settled } from "../form";
import type { ChangeSet } from "../form";

/** Unsaved ticks by room id, so a tab switch doesn't lose them. Memory only. */
export const pickDrafts = createHeldStore<ChangeSet>();

export const NOT_SENT = "Not sent: the removal didn't go through.";

export function useSavePicks(room: string) {
  const removal = useRoomAction();
  const addition = useRoomAction();
  // What was removed, not what was said: the words are made from what is on when drawn.
  const [removed, setRemoved] = useState<readonly string[]>([]);
  const [isSkipped, setIsSkipped] = useState(false);

  const send = async (action: typeof removal, change: AccessChange, words: [string, string]) => {
    const [lead, done] = words;
    const result = await action.run(() => setAccess(room, change), { lead, done });
    refreshRoom(room);
    // The reply holds the whole set: what it already has is no longer a pending change.
    if (result) {
      const held = pickDrafts.get(room) ?? NO_CHANGE;
      pickDrafts.set(room, settled(held, result.access.toolPicks));
    }
    return result?.access ?? (null as RoomAccess | null);
  };

  const save = async ({ add, remove }: ChangeSet) => {
    setRemoved([]);
    setIsSkipped(false);
    removal.clear();
    addition.clear();
    if (remove.length > 0) {
      const done = `Removed: ${remove.join(", ")}.`;
      const access = await send(removal, { removePicks: [...remove] }, ["Not removed", done]);
      if (!access) return setIsSkipped(add.length > 0);
      setRemoved(remove);
    }
    if (add.length > 0) {
      const done = `Added: ${add.join(", ")}.`;
      await send(addition, { addPicks: [...add] }, ["Not added", done]);
    }
  };

  return { removal, addition, removed, isSkipped, save };
}
