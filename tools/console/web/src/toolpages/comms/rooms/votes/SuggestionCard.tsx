// A plain member's suggested invite (spec 7): holders get `Invite`, others only the words.
import { keyedName, look, refreshRoom } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import type { StackCardProps } from "../room/types";
import { HELD_WHY } from "./HoldLine";
import { useInvite } from "./useInvite";
import { useVoteHold } from "./voteHold";

export function SuggestionCard({ room, id, blockedWhy, refreshList }: StackCardProps) {
  const { invite, isPending, line } = useInvite();
  // This card moves up when a voted request goes, so a second press there must not invite.
  const holdWhy = useVoteHold(room) ? HELD_WHY : null;
  const suggestion = room.suggestions.find((row) => row.id === id);
  if (!suggestion) return null;
  const { by, invitee } = suggestion;
  const name = keyedName(invitee);
  const why = blockedWhy ?? holdWhy;
  const send = async () => {
    await invite(room.id, invitee.key, name);
    refreshRoom(room.id);
    refreshList();
  };
  return (
    <div className={look.card} role="group" aria-label={`Suggested invite for ${name}`}>
      <p className={look.lead}>
        <Mark shape="diamond" /> {keyedName(by)} suggests inviting {name}
      </p>
      {room.you.canAct.invite && (
        <div className={look.buttons}>
          <Button offReason={why ?? undefined} pending={isPending} onClick={() => void send()}>
            Invite
          </Button>
          {why && <span className={look.reason}>{why}</span>}
        </div>
      )}
      {line}
    </div>
  );
}
