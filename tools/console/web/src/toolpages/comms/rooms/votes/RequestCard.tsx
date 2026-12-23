// One join request (spec 7): who asks, who has voted, and your vote. Used by the room's stack
// and by the Members tab. Give it `key={request.id}`: a vote's state never moves to another.
import { useEffect, useRef } from "react";
import type { JoinRequest } from "../../../../api/rooms";
import {
  ActionLine,
  keyedName,
  look,
  PersonKey,
  PersonLabel,
  useRoomPart,
} from "../../../../rooms";
import { Mark } from "../../../../ui";
import type { RoomTabProps } from "../room/types";
import { HELD_WHY, HoldLine } from "./HoldLine";
import { useVote } from "./useVote";
import { VoteButtons } from "./VoteButtons";
import { signature, useGiveUp, useUnshownVote, useVoteHold } from "./voteHold";
import { viaWords, voteWords } from "./voteWords";
import type { VoteWords } from "./voteWords";

interface RequestCardProps extends Pick<RoomTabProps, "room" | "now" | "blockedWhy" | "isStale"> {
  request: JoinRequest;
  refreshList(): void;
}

/** The room's hold as this card sees it: why it can't send, and what it says. */
function useHeld({ room, request, isStale }: RequestCardProps) {
  const hold = useVoteHold(room);
  useGiveUp(room, isStale);
  const unshown = useUnshownVote(room);
  const isStillUnshown = (held: typeof hold) =>
    held?.request === request.id && signature([request], request.id) === held.before;
  const isSent = hold?.phase === "sent" && isStillUnshown(hold);
  const isStuck =
    hold !== null && hold.phase !== "sending" && (Boolean(isStale) || room.requests === null);
  return {
    why: hold ? HELD_WHY : null,
    isSent,
    isStuck,
    isGivenUp: isStillUnshown(unshown),
  };
}

function Votes({ words }: { words: VoteWords }) {
  return (
    <>
      {words.approved && (
        <p>
          <Mark shape="check" /> approved: {words.approved}
        </p>
      )}
      {words.notVoted && (
        <p>
          <Mark shape="ring" /> not voted: {words.notVoted}
        </p>
      )}
      <p className={look.hint}>{words.tally}</p>
    </>
  );
}

/** After your vote the buttons go: focus lands on the line that says it's in. */
function VotedLine({ isDone, waiting }: { isDone: boolean; waiting: string }) {
  const ref = useRef<HTMLParagraphElement>(null);
  const wasDone = useRef(isDone);
  useEffect(() => {
    if (isDone && !wasDone.current) ref.current?.focus();
    wasDone.current = isDone;
  }, [isDone]);
  if (!isDone) return null;
  return (
    <p ref={ref} tabIndex={-1} role="status">
      <Mark shape="check" /> You approved{waiting && ` · waiting for ${waiting}`}
    </p>
  );
}

export function RequestCard(props: RequestCardProps) {
  const { room, request, now, blockedWhy } = props;
  const { action, vote, retry } = useVote(room, request, props.refreshList);
  const held = useHeld(props);
  const members = useRoomPart(room.id, "members").data?.members ?? null;
  const you = room.you.key;
  const { joiner } = request;
  const hasApproved = request.approved.some((who) => who.key === you);
  const waiting = request.waitingOn.filter((who) => who.key !== you).map(keyedName);
  return (
    <div className={look.card} role="group" aria-label={`Join request from ${keyedName(joiner)}`}>
      <p className={look.lead}>
        <Mark shape="diamond" /> Join request{request.youCanVote && " · needs your vote"}
      </p>
      <p>
        {keyedName(joiner)} wants to join <PersonLabel person={joiner} />
      </p>
      <p className={look.hint}>
        <PersonKey person={joiner} /> · {viaWords(request, now)}
      </p>
      <Votes words={voteWords(request, you, members)} />
      <VotedLine isDone={hasApproved && !request.youCanVote} waiting={waiting.join(", ")} />
      <VoteButtons
        request={request}
        youKey={you}
        blockedWhy={blockedWhy ?? held.why}
        isPending={action.isPending}
        onVote={vote}
      />
      <HoldLine
        room={room.id}
        isSent={held.isSent}
        isStuck={held.isStuck}
        isGivenUp={held.isGivenUp}
      />
      <ActionLine action={action} onRetry={retry} />
    </div>
  );
}
