// The one path for every button that cancels a join.
import { cancelJoin } from "../../../../../api/rooms";
import { useRoomAction } from "../../../../../rooms";
import type { RoomAction } from "../../../../../rooms";
import { closePlace, useStillHere } from "../../nav";
import { afterCancel } from "./afterCancel";

export function useCancelJoin(
  room: string,
  after: { refreshList(): void; reload(): void },
): { action: RoomAction; cancel(): void } {
  const action = useRoomAction();
  const mark = useStillHere();
  const cancel = async () => {
    const stillHere = mark();
    const reply = await action.run(() => cancelJoin(room), { lead: "Couldn't cancel" });
    after.refreshList();
    // Anything but gone: read again, so the pane shows the stage the daemon is really in.
    if (afterCancel(reply) === "stay") after.reload();
    else if (stillHere()) closePlace();
  };
  return { action, cancel: () => void cancel() };
}
