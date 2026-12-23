// The room's skills and your own as one of the composer's two sources. Yours are always
// Main's, whichever agent Home shows.
import { useEffect } from "react";
import type { CommandRow } from "../../../../../api";
import { refreshRoom, useRoomPart } from "../../../../../rooms";
import { boxFor, useCommandList } from "../../../../../shell/home/composer";
import { sourceLook } from "../../../../../skills";
import { useStore } from "../../../../../state";
import type { RoomComposerProps } from "../../room/types";
import type { RoomSource } from "../parts";
import { roomNote, skillGroups } from "./groups";
import { roomRow, yourRows } from "./rows";
import { runSkill, skillRefusal } from "./run";

const ROOM_LINE = "Runs on the room agent · everyone here sees what you send and the answer";
const YOUR_LINE = "Runs on your Main · private to you unless you share the result";
const NO_MAIN_READ = "Main isn't running, so they can't be read. Start it on Home.";

/** What the "which one?" buttons say, with who will see the run. */
function choiceLabel(row: CommandRow, yourCount: number): string {
  if (row.source === "room") return "Room skill, everyone here sees it";
  const which = yourCount > 1 ? `: ${sourceLook(row.source ?? "").word}` : "";
  return `Your skill${which}, private to you`;
}

/** The skills that can run from `props.room`'s box. */
export function useRoomSkills(props: RoomComposerProps): RoomSource {
  const { room, thread } = props;
  const { tree } = useStore().state.agents;
  const mainId = tree?.main?.id ?? null;
  const readsRoom =
    room.kind !== "dm" && room.mode === "full_trust" && room.yourMode === "full_trust";
  const part = useRoomPart(room.id, readsRoom ? "skills" : null);
  const list = useCommandList(mainId);
  // A pasted or kept `/name` opens no list, so yours is read for it here: without it the
  // name can't be told apart and Send sends nothing.
  const isSlash = boxFor(props.draftKey).get().draft.trimStart().startsWith("/");
  const { reload } = list;
  useEffect(() => {
    if (isSlash) reload();
  }, [isSlash, reload]);
  const roomRows = (part.data?.skills ?? []).map(roomRow);
  const yours = yourRows(list.rows);
  const note = roomNote(room, part);
  // An old or partial read can't say that a name means one thing only.
  const isRoomRead =
    !readsRoom || (part.data !== null && !part.error && part.data.unchecked.length === 0);
  // Before the tree arrives nobody knows yet whether Main runs.
  const yourStatus = tree ? list.status : "loading";
  const yourError = mainId === null ? NO_MAIN_READ : list.error;
  const errors = [
    readsRoom && part.error && `room skills: ${part.error.error}`,
    yourStatus === "error" && `your skills: ${yourError}`,
  ].filter(Boolean);
  const isLoading = yourStatus === "loading" || (readsRoom && !part.data && !part.error);

  const context = {
    room: room.id,
    thread,
    roomOff: readsRoom ? null : (note ?? null),
    roomRows: isRoomRead ? roomRows : null,
    mainId,
  };

  return {
    status: errors.length > 0 ? "error" : isLoading ? "loading" : "ready",
    error: errors.join("; ") || null,
    reload: () => {
      if (readsRoom) refreshRoom(room.id, ["skills"]);
      list.reload();
    },
    groups: (_, query) => {
      // A direct message has only your own group: no line about an agent it never has.
      const line = room.kind === "dm" ? undefined : note;
      return skillGroups({ room: room.id, roomRows, yourRows: yours, note: line }, query);
    },
    find: (name) => {
      if (yourStatus !== "ready" || !isRoomRead) return null;
      const found = [...roomRows, ...yours].filter((row) => row.name === name);
      const yourCount = found.filter((row) => row.source !== "room").length;
      return found.map((row) => ({ label: choiceLabel(row, yourCount), row }));
    },
    line: (message) => {
      if (skillRefusal(message, context) !== null) return null;
      return message.row.source === "room" ? ROOM_LINE : YOUR_LINE;
    },
    run: (message) => runSkill(message, context),
  };
}
