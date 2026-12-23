// A request card's vote: one click, for this request only, under the room's hold (voteHold.ts).
import { useState } from "react";
import type { JoinRequest, RoomHead } from "../../../../api/rooms";
import { voteOnJoin } from "../../../../api/rooms";
import { outcomeOf, refreshRoom, useRoomAction } from "../../../../rooms";
import type { Choice } from "./VoteButtons";
import { answerHold, takeHold } from "./voteHold";

const LEAD = { lead: "Vote not sent" };

/** Sends and tells the hold how it went, also when the card is gone by then. */
async function send(room: string, request: string, choice: Choice) {
  try {
    const result = await voteOnJoin(room, request, choice);
    if (result.kind === "done") answerHold(room, "sent");
    else answerHold(room, outcomeOf(result, LEAD)?.isUncertain ? "unsure" : "refused");
    return result;
  } catch (error) {
    answerHold(room, "unsure");
    throw error;
  }
}

export function useVote(room: RoomHead, request: JoinRequest, refreshList: () => void) {
  const action = useRoomAction();
  const [choice, setChoice] = useState<Choice>("approve");
  const vote = async (next: Choice) => {
    if (!takeHold(room, request)) return;
    setChoice(next);
    await action.run(() => send(room.id, request.id, next), LEAD);
    // Also after a failure: the request may have gone or changed.
    refreshRoom(room.id);
    refreshList();
  };
  return { action, vote, retry: () => void vote(choice) };
}
