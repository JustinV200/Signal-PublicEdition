// Who is in the room's mode: a line per member, our words first, then the member.
import { useState } from "react";
import { look, refreshRoom, SaidName, useRoomPart } from "../../../../../rooms";
import { Button, Mark } from "../../../../../ui";
import { optInWords } from "./modeWords";

/** Lines shown before `Show all`. */
const SHOWN = 20;

export function OptInList({ room }: { room: string }) {
  const part = useRoomPart(room, "members");
  const [isAll, setIsAll] = useState(false);
  if (part.error) {
    return (
      <p className={look.line} role="status">
        ? Couldn&apos;t read who has opted in.
        <Button onClick={() => refreshRoom(room, ["members"])}>Check again</Button>
      </p>
    );
  }
  if (!part.data) return null;
  const { members } = part.data;
  return (
    <>
      <ul className={look.plainList}>
        {(isAll ? members : members.slice(0, SHOWN)).map((member) => {
          const { shape, words } = optInWords(member);
          return (
            <li key={member.key} className={look.line}>
              {shape && <Mark shape={shape} />}
              <span>{words}</span>
              <SaidName
                who={{
                  key: member.key,
                  name: member.name ?? "",
                  keyShort: member.keyShort,
                  keyFull: member.keyFull,
                }}
              />
            </li>
          );
        })}
      </ul>
      {!isAll && members.length > SHOWN && (
        <Button onClick={() => setIsAll(true)}>{`Show all ${members.length}`}</Button>
      )}
    </>
  );
}
