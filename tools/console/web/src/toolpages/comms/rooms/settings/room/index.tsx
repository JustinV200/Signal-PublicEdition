// The room's name, leaving and ending. The results stay here: after a leave or an end the
// standing changes and the controls go, but what happened must still be readable.
import { useRef, useState } from "react";
import { endRoom, leaveRoom } from "../../../../../api/rooms";
import { ActionLine, look } from "../../../../../rooms";
import { Button, visiblePath } from "../../../../../ui";
import { AlsoNotes } from "../../members/AlsoNotes";
import { useAskedFocus } from "../../members/useAskedFocus";
import { closeRoomForGood, currentPlace } from "../../nav";
import type { SectionProps } from "../parts";
import { isOutOfRoom } from "../sections";
import { LeaveRoom } from "./LeaveRoom";
import { goneWords, OWNER_WORDS } from "./leaveWords";
import { RoomNameForm } from "./RoomName";
import { useSave } from "./useSave";

function Gone({ folder }: { folder: string | null }) {
  const { before, after } = goneWords(folder);
  return (
    <p className={look.hint}>
      {before} {folder !== null && <bdi dir="ltr">{visiblePath(folder)}</bdi>}
      {folder !== null && ". "}
      {after}
    </p>
  );
}

export function RoomSection(props: SectionProps) {
  const { room, refreshList } = props;
  const leaveRef = useRef<HTMLDivElement>(null);
  useAskedFocus(room.id, "leave", leaveRef);
  const leave = useSave(room.id, "Leave room");
  const end = useSave(room.id, "End room");
  const isOut = isOutOfRoom(room.standing);
  const isOwner = room.you.role === "owner";

  // Only deleting opens the desktop dialog, so only then does the pending line mention it.
  const [isDeleting, setIsDeleting] = useState(false);

  const onLeave = async (deleteCopy: boolean) => {
    setIsDeleting(deleteCopy);
    // The words come from the reply: some files may not have been deleted.
    const options = { lead: "Not left", done: "You left this room." };
    const result = await leave.save(
      async () => {
        const reply = await leaveRoom(room.id, { deleteCopy });
        if (reply.kind === "done" && reply.words) options.done = reply.words;
        return reply;
      },
      undefined,
      options,
    );
    if (!result) return;
    // Another room may have been opened while the delete ran: that one stays.
    const open = currentPlace();
    if (result.deleted && open && "room" in open && open.room === room.id) {
      closeRoomForGood(room.id);
    }
    refreshList();
  };
  const onEnd = async () => {
    const options = { lead: "Not ended", done: "The room has ended." };
    if (await end.save(() => endRoom(room.id), undefined, options)) refreshList();
  };

  return (
    <>
      {!isOut && <RoomNameForm {...props} />}
      <div ref={leaveRef} tabIndex={-1}>
        {isOut && <Gone folder={room.folder} />}
        {!isOut && isOwner && <p className={look.hint}>{OWNER_WORDS}</p>}
        {!isOut && !isOwner && (
          <LeaveRoom room={room} isPending={leave.action.isPending} onLeave={onLeave} />
        )}
      </div>
      <ActionLine action={leave.action} usesDialog={isDeleting} />
      <AlsoNotes notes={leave.also.notes} dismiss={leave.also.dismiss} />
      {!isOut && isOwner && (
        <div className={look.field}>
          <Button pending={end.action.isPending} onClick={() => void onEnd()}>
            End room
          </Button>
          <p className={look.hint}>Ends the room for everyone. Members keep their copies.</p>
        </div>
      )}
      <ActionLine action={end.action} usesDialog />
      <AlsoNotes notes={end.also.notes} dismiss={end.also.dismiss} />
    </>
  );
}
