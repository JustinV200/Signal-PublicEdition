// Waiting for the votes (spec 6.3).
import type { ReactNode } from "react";
import type { JoinState } from "../../../../api/rooms";
import { keyedName, look, plainName } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";

export function WaitingView(props: {
  join: JoinState;
  /** The last read failed: the rows are old. */
  isStale: boolean;
  isCancelling: boolean;
  onCancel(): void;
}): ReactNode {
  const { join, isStale, isCancelling, onCancel } = props;
  const name = plainName(join.name);
  const left = join.votes?.waitingOn.length ?? 0;
  const rows = join.votes
    ? [
        ...join.votes.approved.map((person) => ({ person, isApproved: true })),
        ...join.votes.waitingOn.map((person) => ({ person, isApproved: false })),
      ]
    : [];
  return (
    <div className={look.form}>
      <p className={look.lead} role="status">
        <Mark shape="half" />{" "}
        {left
          ? `Waiting for ${left} ${left === 1 ? "vote" : "votes"} to join ${name}`
          : `Joining ${name}…`}
      </p>
      {rows.length > 0 && (
        <ul className={look.plainList} aria-label="Votes">
          {rows.map(({ person, isApproved }) => (
            <li key={person.key}>
              <Mark shape={isApproved ? "check" : "ring"} /> {keyedName(person)}{" "}
              {isApproved ? "approved" : "hasn't voted"}
            </li>
          ))}
        </ul>
      )}
      <p className={look.hint}>
        Owner, managers and members who can approve joins can override for absent members.
      </p>
      {isStale && (
        <p className={look.line} role="status">
          <Mark shape="cross" /> Lost the link to {name}; retrying.
        </p>
      )}
      <div className={look.buttons}>
        <Button pending={isCancelling} onClick={onCancel}>
          Cancel request
        </Button>
      </div>
    </div>
  );
}
