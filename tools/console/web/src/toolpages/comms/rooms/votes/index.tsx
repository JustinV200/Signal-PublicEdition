// Public entry point of the votes folder: the stack's cards, the request card the Members tab
// lists, and the invite send both use.
import type { StackCardProps } from "../room/types";
import { RequestCard } from "./RequestCard";

export { RequestCard } from "./RequestCard";
export { SuggestionCard } from "./SuggestionCard";
export { useInvite } from "./useInvite";

/** The stack's card: finds its request by id, and is gone once the request is. */
export function JoinRequestCard(props: StackCardProps) {
  const request = props.room.requests?.find((row) => row.id === props.id);
  if (!request) return null;
  return <RequestCard key={request.id} {...props} request={request} />;
}
