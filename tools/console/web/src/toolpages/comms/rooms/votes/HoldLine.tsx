// What a card says about the room's hold: the vote is sent, the room can't be read, or the
// vote never showed and the hold gave up.
import { look, refreshRoom } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";

/** Why the vote buttons are off under a hold. */
export const HELD_WHY = "Waiting for the last vote to show";

interface HoldLineProps {
  room: string;
  /** This card's own vote went and doesn't show yet. */
  isSent: boolean;
  /** The reads are failing, so the hold can't end by itself. */
  isStuck: boolean;
  /** Good reads never showed this card's vote, so voting is on again. */
  isGivenUp: boolean;
}

export function HoldLine({ room, isSent, isStuck, isGivenUp }: HoldLineProps) {
  return (
    <>
      {isGivenUp && (
        <p className={look.line} role="alert">
          <Mark shape="cross" /> Your vote doesn&apos;t show yet. Check before you vote again.
          <Button onClick={() => refreshRoom(room)}>Check again</Button>
        </p>
      )}
      {isSent && (
        <p role="status">
          <Mark shape="check" /> Vote sent
        </p>
      )}
      {isStuck && (
        <p className={look.line} role="alert">
          <Mark shape="cross" /> Couldn&apos;t read the room again. Voting is off until it updates.
          <Button onClick={() => refreshRoom(room)}>Check again</Button>
        </p>
      )}
    </>
  );
}
