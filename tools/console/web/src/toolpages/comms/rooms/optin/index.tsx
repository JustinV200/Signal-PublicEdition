// The opt-in card and pane: a room was raised, and you stay where you are until you say so.
import { look, refreshRoom, RoomName, standingWords, useRoomHead } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import { hideCard, openPlace, openRoom, showCard, useStillHere } from "../nav";
import type { PlaceProps } from "../nav";
import type { StackCardProps } from "../room/types";
import { cardWords, nothingWords } from "./optInWords";
import { Review } from "./Review";

export function OptInCard({ room }: StackCardProps) {
  // A standing that couldn't be read means the mode beside it claims nothing.
  if (room.unchecked.includes("standing")) return null;
  return (
    <div className={look.card}>
      <p className={look.lead}>
        <Mark shape="half" /> {cardWords(room)}
      </p>
      <div className={look.buttons}>
        <Button onClick={() => openPlace({ kind: "optIn", room: room.id, name: room.name })}>
          Review and opt in
        </Button>
        <Button onClick={() => hideCard(`optIn:${room.id}`)}>Not now</Button>
      </div>
    </div>
  );
}

export function OptInPane({ place, refreshList, now }: PlaceProps<"optIn">) {
  const head = useRoomHead(place.room);
  const mark = useStillHere();
  const room = head.data;
  const back = () => openRoom(place.room);
  const out = room && ["removed", "ended", "left"].includes(room.standing.state);
  const noteDone = () => {
    const isHere = mark();
    return () => {
      showCard(`optIn:${place.room}`);
      if (isHere()) openRoom(place.room);
    };
  };
  return (
    <div className={look.form}>
      <h2>Opt in</h2>
      <p>
        Room: <RoomName name={place.name} />
      </p>
      {!room && (
        <p className={look.line} role="status">
          {head.error ? `? Couldn't read the room: ${head.error.error}` : "Reading the room…"}
          {head.error && <Button onClick={() => refreshRoom(place.room)}>Try again</Button>}
        </p>
      )}
      {room && out && <p>{standingWords(room.standing, now)?.lead}</p>}
      {room && !out && !room.optInNeeded && (
        <p role="status">Nothing to opt in to now. {nothingWords(room)}</p>
      )}
      {room && !out && room.optInNeeded ? (
        <Review room={place.room} noteDone={noteDone} onCancel={back} refreshList={refreshList} />
      ) : (
        <div className={look.buttons}>
          <Button onClick={back}>{room?.optInNeeded === false ? "Open the room" : "Back"}</Button>
        </div>
      )}
    </div>
  );
}
