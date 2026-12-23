// Which "needs you" cards show above the tabs (spec 7): at most two. Pure.
import type { RoomHead } from "../../../../api/rooms";

export interface StackCard {
  key: string;
  kind: "newOwner" | "optIn" | "request" | "suggestion";
  id: string;
}

const MAX_SHOWN = 2;

// Newest first; undated ones keep the server's order, after the dated. ISO text sorts by time.
const newestFirst = <T extends { at: string | null }>(rows: readonly T[]) =>
  [...rows].sort((a, b) => (b.at ?? "").localeCompare(a.at ?? ""));

export function stackCards(
  head: RoomHead,
  hasHeldCode: boolean,
  hidden: ReadonlySet<string>,
): { shown: StackCard[]; more: number } {
  const cards: StackCard[] = [];
  const add = (kind: StackCard["kind"], id: string) =>
    cards.push({ key: `${kind}:${id || head.id}`, kind, id });
  if (head.recoveryCodeWaiting || hasHeldCode) add("newOwner", "");
  if (head.optInNeeded && !hidden.has(`optIn:${head.id}`)) add("optIn", "");
  // The ones you can still vote on come before the ones you've voted on.
  const requests = newestFirst(head.requests ?? []).sort(
    (a, b) => Number(b.youCanVote) - Number(a.youCanVote),
  );
  for (const request of requests) add("request", request.id);
  for (const suggestion of newestFirst(head.suggestions)) add("suggestion", suggestion.id);
  return { shown: cards.slice(0, MAX_SHOWN), more: Math.max(cards.length - MAX_SHOWN, 0) };
}
