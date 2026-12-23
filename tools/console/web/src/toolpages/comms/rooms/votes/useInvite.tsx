// Sending an invite and saying whether it arrived: the daemon answers done either way, and
// nothing sends it again to someone who was offline.
import { useState } from "react";
import { invitePerson } from "../../../../api/rooms";
import { ActionLine, look, useRoomAction, WarnText } from "../../../../rooms";
import type { RoomAction } from "../../../../rooms";
import { Mark } from "../../../../ui";

export interface InviteReply {
  who: string;
  delivered: boolean;
}

export function InviteLine({ who, delivered }: InviteReply) {
  return (
    <p className={look.line} role="status">
      {delivered ? (
        <span>
          <Mark shape="check" /> Invite sent to {who}. It expires in 24 h; members still vote.
        </span>
      ) : (
        <WarnText>
          {who} wasn&apos;t reached, so they have no invite. Invite them again when they&apos;re
          online.
        </WarnText>
      )}
    </p>
  );
}

export function useInvite() {
  const action: RoomAction = useRoomAction();
  const [reply, setReply] = useState<InviteReply | null>(null);
  const invite = async (room: string, key: string, who: string) => {
    setReply(null);
    const done = await action.run(() => invitePerson(room, key), { lead: "Invite not sent" });
    if (done) setReply({ who, delivered: done.delivered });
  };
  const line = (
    <>
      <ActionLine action={action} />
      {reply && <InviteLine {...reply} />}
    </>
  );
  return { isPending: action.isPending, invite, line };
}
