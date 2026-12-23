// The desktop's room list as the phone shows it: opening works, and what would change who is in
// a room is done at the PC.
import { useState } from "react";
import type { RoomsListing } from "../../api/rooms";
import { look, RoomList } from "../../rooms";

const AT_PC = "Do this at your PC.";
/** The lists whose shortness means "no rooms" can't be claimed. */
const LISTS = ["rooms", "invites", "joining"] as const;

export interface PhoneRoomListProps {
  listing: RoomsListing;
  isStale: boolean;
  now: number;
  onOpen: (room: string) => void;
}

/** The list; invites and joins say they are done at the PC. */
export function PhoneRoomList({ listing, isStale, now, onOpen }: PhoneRoomListProps) {
  // A room you're still joining opens nothing here; tapping it says why.
  const [isJoiningAsked, setJoiningAsked] = useState(false);
  const { rooms, dms, invites, joining, unchecked } = listing;
  const isEmpty =
    rooms.length + dms.length + invites.length + joining.length === 0 &&
    !LISTS.some((name) => unchecked.includes(name));
  if (isEmpty) return <p>No rooms yet. Create or join one at your PC.</p>;
  return (
    <>
      <p className={look.hint} role="status">
        {isJoiningAsked && AT_PC}
      </p>
      <RoomList
        listing={listing}
        openId={null}
        now={now}
        isStale={isStale}
        onOpen={onOpen}
        onOpenJoining={() => setJoiningAsked(true)}
        inviteActions={() => <p className={look.hint}>{AT_PC}</p>}
      />
    </>
  );
}
