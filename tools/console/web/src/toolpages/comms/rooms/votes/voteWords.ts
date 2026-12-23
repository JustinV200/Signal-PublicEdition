// What a join request card says about who voted and how the person came. Pure. Every name has
// the member's short key before it, so two people can't pass for each other.
import type { JoinRequest, Member } from "../../../../api/rooms";
import { keyedName, listNames } from "../../../../rooms";
import { formatWhen } from "../../../../time";

/** Past this many absent members the override button counts them instead. */
const MAX_NAMED = 3;

export interface VoteWords {
  /** "" when nobody has approved. */
  approved: string;
  /** "" when nobody is left to vote. */
  notVoted: string;
  /** `2 of 4`. */
  tally: string;
}

/** `members` is null until read: nobody is then said to be offline. */
export function voteWords(
  request: Pick<JoinRequest, "approved" | "waitingOn">,
  youKey: string,
  members: readonly Pick<Member, "key" | "online">[] | null,
): VoteWords {
  const name = (who: JoinRequest["approved"][number]) =>
    who.key === youKey ? "you" : keyedName(who);
  const isOffline = (key: string) =>
    members?.some((member) => member.key === key && member.online === false) ?? false;
  const { approved, waitingOn } = request;
  return {
    approved: approved.map(name).join(", "),
    notVoted: waitingOn
      .map((who) => (isOffline(who.key) ? `${name(who)} (offline)` : name(who)))
      .join(", "),
    tally: `${approved.length} of ${approved.length + waitingOn.length}`,
  };
}

/** Whom an override would vote for: `A and B`, or `4 members` past three. */
export function absentWords(others: readonly string[]): string {
  return others.length > MAX_NAMED ? `${others.length} members` : listNames(others);
}

/** How they asked: `with <inviter>'s code R4T9P · 14:02`, as far as the daemon says. */
export function viaWords(
  request: Pick<JoinRequest, "via" | "inviter" | "codePublic" | "at">,
  now: number,
): string {
  const { via, inviter, codePublic, at } = request;
  const from = inviter ? keyedName(inviter) : "";
  let words = from ? `invited by ${from}` : "by invite";
  if (via === "code") {
    words = from && codePublic ? `with ${from}'s code ${codePublic}` : "with a join code";
  }
  const when = at ? formatWhen(at, now) : "";
  return when ? `${words} · ${when}` : words;
}
