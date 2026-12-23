// Leave, keeping your copy or deleting it. Keeping asks here; deleting asks on the desktop,
// after the page has said what goes. The choice is "keep" every time the section opens.
import { useId, useState } from "react";
import type { RoomHead } from "../../../../../api/rooms";
import { look } from "../../../../../rooms";
import { Button } from "../../../../../ui";
import { AskFirst } from "../form";
import { DELETE_WORDS, KEEP_QUESTION } from "./leaveWords";

export interface LeaveRoomProps {
  room: RoomHead;
  isPending: boolean;
  onLeave(deleteCopy: boolean): void;
}

/** No link or failed read greys this: the daemon refuses what it must. */
export function LeaveRoom({ room, isPending, onLeave }: LeaveRoomProps) {
  const name = useId();
  const [isDelete, setIsDelete] = useState(false);
  const [isAsking, setIsAsking] = useState(false);
  const choice = (label: string, value: boolean) => (
    <label className={look.choice}>
      <input
        type="radio"
        name={name}
        checked={isDelete === value}
        onChange={() => {
          setIsDelete(value);
          setIsAsking(false);
        }}
      />
      <span>{label}</span>
    </label>
  );
  return (
    <div className={look.field}>
      {room.standing.state === "unknown" && (
        <p className={look.hint}>? Couldn&apos;t check if you&apos;re still in this room.</p>
      )}
      <fieldset className={look.choices}>
        <legend>Leave room</legend>
        {choice("Keep your copy of the files", false)}
        {choice("Delete your copy", true)}
      </fieldset>
      {isDelete && <p className={look.line}>! {DELETE_WORDS}</p>}
      <div className={look.buttons}>
        <Button pending={isPending} onClick={() => (isDelete ? onLeave(true) : setIsAsking(true))}>
          {isDelete ? "Leave and delete copy" : "Leave"}
        </Button>
      </div>
      {isAsking && !isDelete && (
        <AskFirst
          question={KEEP_QUESTION}
          yes="Leave and keep copy"
          onNo={() => setIsAsking(false)}
          onYes={() => {
            setIsAsking(false);
            onLeave(false);
          }}
        />
      )}
    </div>
  );
}
