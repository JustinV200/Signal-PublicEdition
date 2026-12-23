// An invite's Review and Decline, in its list row. Review signs nothing: it links to the
// inviter's PC so the room can be read.
import type { ReactNode } from "react";
import { acceptInvite, cancelJoin, declineInvite, getJoin } from "../../../../../api/rooms";
import type { InviteRow } from "../../../../../api/rooms";
import { ActionLine, keyedName, look, useRoomAction } from "../../../../../rooms";
import { Button, Mark } from "../../../../../ui";
import { openPlace, useStillHere } from "../../nav";

/** A declined invite also drops a review left open at its summary. */
async function dropReview(room: string): Promise<void> {
  try {
    if ((await getJoin(room)).stage === "summary") await cancelJoin(room);
  } catch {
    // Usually there is no join. One that couldn't be cancelled stays under JOINING, with its
    // own Cancel.
  }
}

export default function InviteActions({ invite }: { invite: InviteRow }): ReactNode {
  const review = useRoomAction();
  const decline = useRoomAction();
  const mark = useStillHere();
  const { inviter } = invite;
  const isBusy = review.isPending || decline.isPending;

  const onReview = async () => {
    const stillHere = mark();
    const reply = await review.run(() => acceptInvite(invite.invite, inviter.key), { lead: "" });
    if (!reply || !stillHere()) return;
    const { room, name } = reply.join;
    openPlace({ kind: "joining", room, name: name || invite.roomName });
  };
  const onDecline = async () => {
    await decline.run(
      async () => {
        const result = await declineInvite(invite.invite, inviter.key);
        if (result.kind === "done") await dropReview(invite.room);
        return result;
      },
      { lead: "Couldn't decline" },
    );
  };

  return (
    <>
      <Button pending={review.isPending} onClick={() => !isBusy && void onReview()}>
        Review
      </Button>
      <Button pending={decline.isPending} onClick={() => !isBusy && void onDecline()}>
        Decline
      </Button>
      {review.isPending && (
        <span className={look.hint} role="status">
          <Mark shape="half" /> Reading the room…
        </span>
      )}
      <ActionLine action={review} />
      {review.outcome?.code === "unreachable" && (
        <span className={look.hint}>
          {keyedName(inviter)} has to be online for this. The invite stays here until it expires.
        </span>
      )}
      <ActionLine action={decline} />
    </>
  );
}
