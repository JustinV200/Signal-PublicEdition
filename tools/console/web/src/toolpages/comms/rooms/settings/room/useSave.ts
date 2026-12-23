// One signing write from Settings: its result line, what else it changed, and the reread.
import { useAlsoNotes } from "../../members/AlsoNotes";
import { refreshRoom, useRoomAction } from "../../../../../rooms";
import type { RunOptions } from "../../../../../rooms";
import type { RoomsResult } from "../../../../../api/rooms";

/**
 * `what` names the change in the "also changed" note. `save` runs the write, calls `onDone`
 * only when it went through (so a failed one keeps the edit), and always reads again.
 */
export function useSave(room: string, what: string) {
  const action = useRoomAction();
  const also = useAlsoNotes(room);
  const save = async <T extends { also?: string[] | null }>(
    call: () => Promise<RoomsResult<T>>,
    onDone: () => void = () => {},
    options: RunOptions = { lead: "Not saved", done: "Saved." },
  ) => {
    const result = await action.run(call, options);
    if (result) {
      onDone();
      if (result.also !== undefined) also.report({ what, also: result.also });
    }
    refreshRoom(room);
    return result;
  };
  return { action, also, save };
}
