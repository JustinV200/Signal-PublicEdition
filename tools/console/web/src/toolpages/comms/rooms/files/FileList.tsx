// The room's files, in the daemon's order. A sync doesn't move a row under the pointer, and a
// long list is drawn a page at a time.
import { useRef, useState } from "react";
import type { RoomFile, RoomHead } from "../../../../api/rooms";
import { look } from "../../../../rooms";
import { Button, useIsHeld, useSteadyOrder } from "../../../../ui";
import { FileRow } from "./FileRow";
import { isOut } from "./fileWords";

/** A room can hold 20,000 files. */
const PAGE = 200;

export function FileList(props: { room: RoomHead; rows: RoomFile[]; now: number }) {
  const { room, rows, now } = props;
  const [limit, setLimit] = useState(PAGE);
  const listRef = useRef<HTMLUListElement>(null);
  const order = useSteadyOrder(
    rows.map((row) => row.path),
    useIsHeld(listRef),
  );
  const byPath = new Map(rows.map((row) => [row.path, row]));
  const shown = order.flatMap((path) => byPath.get(path) ?? []).slice(0, limit);
  return (
    <>
      <ul ref={listRef} className={look.rows}>
        {shown.map((file) => (
          <FileRow
            key={file.path}
            room={room.id}
            file={file}
            now={now}
            you={room.you.key}
            isOut={isOut(room)}
          />
        ))}
      </ul>
      {rows.length > shown.length && (
        <p className={look.line}>
          Showing {shown.length.toLocaleString("en-US")} of {rows.length.toLocaleString("en-US")}{" "}
          files
          <Button onClick={() => setLimit(limit + PAGE)}>Show {PAGE} more</Button>
        </p>
      )}
    </>
  );
}
