// One room's pane: reads its head, keeps it watched, and says which room is on screen. Until
// there is a head it shows the loading, error or gone words.
import { useEffect, useState } from "react";
import { setLastOpen } from "../../../../api/rooms";
import type { RoomsListing } from "../../../../api/rooms";
import { look, refreshRoom, useRoomHead, useRoomWatch } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import { closeRoomForGood, noteShown, sendLastOpen } from "../nav";
import { RoomBody } from "./body/RoomBody";
import { NoHead } from "./NoHead";
import { roomTitle, unreadFor } from "./body/roomRow";

export interface RoomPaneProps {
  room: string;
  listing: RoomsListing;
  refreshList(): void;
  now: number;
  /** The sheet already says Rooms can't be read, with the fix. */
  isListDown?: boolean;
  /** False while the list's unread counts may be old. */
  isListFresh?: boolean;
}

/** Watches the room, remembers it as the last opened, and says it is the one on screen. */
function useOpenRoom(room: string, lastRoom: string | null): void {
  useRoomWatch(room);
  // The list's word as the room opened; a later list mustn't send this room again.
  const [listed] = useState(lastRoom);
  useEffect(() => sendLastOpen(room, listed, setLastOpen), [room, listed]);
  useEffect(() => {
    noteShown(room);
    return () => noteShown(null);
  }, [room]);
}

export function RoomPane(props: RoomPaneProps) {
  const { room, listing, refreshList, now, isListDown = false } = props;
  const head = useRoomHead(room);
  useOpenRoom(room, listing.lastRoom);

  const title = roomTitle(listing, room, head.data) || "the room";
  if (head.error?.code === "no_room" || !head.data) {
    return (
      <NoHead
        head={head}
        title={title}
        isListDown={isListDown}
        onClose={() => {
          closeRoomForGood(room);
          refreshList();
        }}
        onRetry={() => refreshRoom(room)}
      />
    );
  }
  // One failed read can stick while the list is fine, so the line carries its own way out.
  const stale = head.error && (
    <p className={look.line} role="status">
      <Mark shape="half" /> Not updating: {head.error.error}
      <Button onClick={() => refreshRoom(room)}>Check again</Button>
    </p>
  );
  return (
    <RoomBody
      room={head.data}
      unread={unreadFor(listing, room)}
      listing={listing}
      isListFresh={props.isListFresh}
      refreshList={refreshList}
      now={now}
      stale={stale}
    />
  );
}
