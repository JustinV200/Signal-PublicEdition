// A request's Approve, Deny and Override. Override asks first; the others send at once.
import { useState } from "react";
import { keyedName, look } from "../../../../rooms";
import { Button, ConfirmInPlace } from "../../../../ui";
import type { JoinRequest } from "../../../../api/rooms";
import { absentWords } from "./voteWords";

export type Choice = "approve" | "deny" | "override";

interface VoteButtonsProps {
  request: JoinRequest;
  youKey: string;
  blockedWhy: string | null;
  isPending: boolean;
  onVote(choice: Choice): Promise<void>;
}

export function VoteButtons(props: VoteButtonsProps) {
  const { request, youKey, blockedWhy, isPending, onVote } = props;
  const [isAsking, setIsAsking] = useState(false);
  const others = request.waitingOn.filter((who) => who.key !== youKey);
  const absent = absentWords(others.map(keyedName));
  const canOverride = request.youCanOverride && others.length > 0;
  const common = { offReason: blockedWhy ?? undefined, pending: isPending };
  // The right, or the last absent member, can go while the question is up.
  if (isAsking && !canOverride) setIsAsking(false);
  if (isAsking && canOverride)
    return (
      <ConfirmInPlace
        question={`Approve for ${absent} too? It's signed in your name and every member sees it.`}
        onYes={async () => {
          await onVote("override");
          setIsAsking(false);
        }}
        onNo={() => setIsAsking(false)}
      />
    );
  return (
    <div className={look.buttons}>
      {request.youCanVote && (
        <>
          <Button primary {...common} onClick={() => void onVote("approve")}>
            Approve
          </Button>
          <Button {...common} onClick={() => void onVote("deny")}>
            Deny
          </Button>
        </>
      )}
      {canOverride && (
        <Button {...common} onClick={() => setIsAsking(true)}>
          Override for {absent}
        </Button>
      )}
      {blockedWhy && (request.youCanVote || canOverride) && (
        <span className={look.reason}>{blockedWhy}</span>
      )}
    </div>
  );
}
