// `Invite to room…`: your other rooms where you may invite this person. A room that couldn't be
// read is said so, never counted as one where you can't.
import { useEffect, useState } from "react";
import { UnauthorizedError } from "../../../../../api";
import { getRoom } from "../../../../../api/rooms";
import type { Member, RoomsListing } from "../../../../../api/rooms";
import { keyedName, look, NOT_BUILT_WORDS, plainName, RoomName } from "../../../../../rooms";
import { useStore } from "../../../../../state";
import { Button, ConfirmInPlace } from "../../../../../ui";
import { yourRooms } from "../../dms";
import { useInvite } from "../../votes";

/** The rooms an invite could go to. */
export const otherRooms = (listing: RoomsListing, room: string) =>
  yourRooms(listing).filter((row) => row.id !== room);

interface Found {
  id: string;
  name: string;
  canInvite: boolean;
}

/** Null while reading. */
function useInvitable(listing: RoomsListing, room: string) {
  const [read, setRead] = useState<{ rooms: Found[]; missed: number } | null>(null);
  const { dispatch } = useStore();
  // Once, when opened: the rows under the pointer must not move.
  useEffect(() => {
    let isOpen = true;
    const rows = otherRooms(listing, room);
    void Promise.allSettled(rows.map((row) => getRoom(row.id))).then((replies) => {
      if (!isOpen) return;
      const rooms = replies.flatMap((reply, index) => {
        if (reply.status === "fulfilled")
          return [{ ...rows[index], canInvite: reply.value.head.you.canAct.invite }];
        if (reply.reason instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        return [];
      });
      setRead({ rooms, missed: rows.length - rooms.length });
    });
    return () => {
      isOpen = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return read;
}

interface InviteToRoomProps {
  listing: RoomsListing;
  room: string;
  member: Member;
  onClose(): void;
}

export function InviteToRoom({ listing, room, member, onClose }: InviteToRoomProps) {
  const read = useInvitable(listing, room);
  const { invite, isPending, line } = useInvite();
  // The room picked and not yet confirmed: picking one sends nothing.
  const [asked, setAsked] = useState<Found | null>(null);
  const who = keyedName(member);
  const canNone = read !== null && read.missed === 0 && read.rooms.every((row) => !row.canInvite);
  const send = async (to: Found) => {
    await invite(to.id, member.key, who);
    setAsked(null);
  };
  return (
    <div role="group" aria-label={`Invite ${who} to a room`}>
      <p className={look.lead}>Invite {who} to:</p>
      <div className={look.buttons}>
        {asked ? (
          <ConfirmInPlace
            question={`Invite ${who} to ${plainName(asked.name)}?`}
            onYes={() => send(asked)}
            onNo={() => setAsked(null)}
          />
        ) : (
          <>
            {read === null && <span role="status">Reading your rooms…</span>}
            {canNone && <span className={look.reason}>No other room to invite them to</span>}
            {!!read?.missed && <span role="status">? Couldn&apos;t check every room.</span>}
            {read?.rooms.map((row) =>
              row.canInvite ? (
                <Button key={row.id} pending={isPending} onClick={() => setAsked(row)}>
                  <RoomName name={row.name} />
                </Button>
              ) : (
                <Button key={row.id} offReason={NOT_BUILT_WORDS} onClick={() => {}}>
                  Suggest for <RoomName name={row.name} />…
                </Button>
              ),
            )}
            {read?.rooms.some((row) => !row.canInvite) && (
              <span className={look.reason}>Suggest: {NOT_BUILT_WORDS}</span>
            )}
            <Button onClick={onClose}>Close</Button>
          </>
        )}
        {line}
      </div>
    </div>
  );
}
