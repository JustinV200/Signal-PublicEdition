// A repo row's writes. Sharing again opens the desktop dialog and has its own line, so a
// Stop or Unlink is never held up behind it.
import { setRepoRules, stopSharingRepo, unlinkRepo } from "../../../../api/rooms";
import type { LinkedRepo } from "../../../../api/rooms";
import { refreshRoom, useRoomAction } from "../../../../rooms";
import type { RoomAction } from "../../../../rooms";

export function useRepoActions(room: string, repo: LinkedRepo) {
  const give = useRoomAction();
  const take = useRoomAction();

  const run = async (
    action: RoomAction,
    call: Parameters<RoomAction["run"]>[0],
    lead: string,
    done: string,
  ) => {
    await action.run(call, { lead, done });
    refreshRoom(room);
  };

  return {
    give,
    take,
    /** Sends the rules on screen. */
    shareAgain() {
      const { branches, folders, exclude } = repo.rules;
      const body = { repo: repo.id, branches, folders, exclude };
      void run(give, () => setRepoRules(room, body), "Not shared", "Shared again.");
    },
    stop() {
      void run(take, () => stopSharingRepo(room, repo.id), "Still shared", "Stopped sharing.");
    },
    unlink() {
      void run(take, () => unlinkRepo(room, repo.id), "Not unlinked", "Unlinked.");
    },
  };
}
