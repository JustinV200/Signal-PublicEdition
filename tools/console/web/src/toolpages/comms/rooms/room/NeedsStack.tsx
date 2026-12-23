// The cards that need you, between the head and the tabs.
import type { ComponentType } from "react";
import { look, refreshRoom } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import { openTab, useNav } from "../nav";
import { OptInCard } from "../optin";
import { NewOwnerCard, useHeldCode } from "../recovery";
import { JoinRequestCard, SuggestionCard } from "../votes";
import styles from "./room.module.css";
import { stackCards } from "./stackCards";
import type { StackCard } from "./stackCards";
import type { RoomTabProps, StackCardProps } from "./types";

const CARDS: Record<StackCard["kind"], ComponentType<StackCardProps>> = {
  newOwner: NewOwnerCard,
  optIn: OptInCard,
  request: JoinRequestCard,
  suggestion: SuggestionCard,
};

/** What the console couldn't check: said, so it never reads as nothing waiting. */
function unknownLines({ requests, sharesWaiting, unchecked }: RoomTabProps["room"]): string[] {
  return [
    requests === null && "Couldn't load the requests.",
    unchecked.includes("suggestions") && "Couldn't load the suggestions.",
    sharesWaiting === null && "Couldn't load what's waiting to be shared.",
  ].filter((line): line is string => Boolean(line));
}

export function NeedsStack(props: RoomTabProps) {
  const { hiddenCards } = useNav();
  const hasHeldCode = useHeldCode(props.room.id) !== null;
  const { shown, more } = stackCards(props.room, hasHeldCode, hiddenCards);
  const unknown = unknownLines(props.room);
  if (shown.length === 0 && unknown.length === 0) return null;
  return (
    <div className={styles.stack} role="region" aria-label="Needs you">
      {unknown.map((line) => (
        <p key={line} className={`${look.line} ${styles.unknown}`} role="status">
          <Mark shape="cross" /> {line}
        </p>
      ))}
      {unknown.length > 0 && (
        <div className={styles.after}>
          <Button
            onClick={() => {
              refreshRoom(props.room.id);
              props.refreshList();
            }}
          >
            Check again
          </Button>
        </div>
      )}
      {shown.map(({ key, kind, id }) => {
        const Card = CARDS[kind];
        return <Card key={key} {...props} id={id} />;
      })}
      {more > 0 && (
        <div>
          <Button onClick={() => openTab(props.room.id, "members", "pending")}>
            + {more} more in Members
          </Button>
        </div>
      )}
    </div>
  );
}
