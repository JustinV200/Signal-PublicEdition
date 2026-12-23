// Reads the members of every room on your list once, when the pane opens: the rows under the
// pointer must not move.
import { useEffect, useState } from "react";
import { UnauthorizedError } from "../../../../api";
import { getRoom } from "../../../../api/rooms";
import type { RoomsListing } from "../../../../api/rooms";
import { useStore } from "../../../../state";
import { reachable, yourRooms } from "./people";
import type { Reachable } from "./people";

/** `people` is null while reading; `missed` counts rooms whose members couldn't be read. */
export function usePeople(listing: RoomsListing) {
  const [read, setRead] = useState<{ people: Reachable[] | null; missed: number }>({
    people: null,
    missed: 0,
  });
  const { dispatch } = useStore();
  useEffect(() => {
    let isOpen = true;
    const rows = yourRooms(listing);
    void Promise.allSettled(rows.map((row) => getRoom(row.id, ["members"]))).then((replies) => {
      if (!isOpen) return;
      const rooms = replies.flatMap((reply, index) => {
        if (reply.status === "rejected") {
          if (reply.reason instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
          return [];
        }
        const part = reply.value.members;
        return part.ok ? [{ name: rows[index].name, members: part.data.members }] : [];
      });
      // A list that couldn't load every room counts as one missed.
      const unlisted = listing.unchecked.includes("rooms") ? 1 : 0;
      setRead({ people: reachable(rooms), missed: rows.length - rooms.length + unlisted });
    });
    return () => {
      isOpen = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return read;
}
