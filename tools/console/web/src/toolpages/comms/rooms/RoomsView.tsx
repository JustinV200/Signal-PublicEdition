// The View sheet: the room list and the open place, side by side from 860px, one at a time
// below it. The frame reads the list (`data`); rooms' own reads keep it live between polls.
import { useEffect, useMemo, useRef } from "react";
import { isDict } from "../../../api/toolpages";
import { parseListing } from "../../../api/rooms";
import type { RoomsListing } from "../../../api/rooms";
import { refreshRoom, useRoomHead, useRoomsListing } from "../../../rooms";
import { ListStateBlock } from "../../frame";
import type { ListState } from "../../frame";
import { useNow } from "../shared";
import { placeFor, useIsStacked, useNav } from "./nav";
import { placeKey } from "./places";
import { roomTitle } from "./room/body/roomRow";
import { RoomsBody } from "./RoomsBody";
import styles from "./rooms.module.css";
import { usePaneFocus } from "./usePaneFocus";

/**
 * Tells the frame about the open room or DM: its name for the sheet's h2 (the page's title
 * otherwise), and that it has its own message box.
 */
function useSheetTitle(state: ListState, listing: RoomsListing | null, room: string | null): void {
  const head = useRoomHead(room);
  const title = room && listing ? roomTitle(listing, room, head.data) : "";
  const { setSheetHead } = state;
  useEffect(() => {
    setSheetHead(room ? { title: title || undefined, hasOwnBox: true } : null);
    return () => setSheetHead(null);
  }, [room, title, setSheetHead]);
}

export function RoomsView({ data, state }: { data: unknown; state: ListState }) {
  const seed = useMemo(() => (isDict(data) ? parseListing(data) : null), [data]);
  const { listing, error, isFresh, refresh } = useRoomsListing({
    seed,
    seedError: state.staleWhy,
  });
  const now = useNow();
  const nav = useNav();
  const isStacked = useIsStacked();
  const place = listing && placeFor(nav.place, nav.lastRoom, listing, isStacked);
  const roomId = place?.kind === "room" ? place.room : null;
  useSheetTitle(state, listing, roomId);

  const rootRef = useRef<HTMLDivElement>(null);
  const paneRef = useRef<HTMLDivElement>(null);
  const noteScroll = usePaneFocus({
    paneKey: place ? placeKey(place) : null,
    paneRoom: place && "room" in place ? place.room : null,
    isRoom: place?.kind === "room",
    isStacked,
    lastRoom: nav.lastRoom,
    rootRef,
    paneRef,
  });

  const checkAgain = () => {
    refresh();
    state.checkAgain();
    if (roomId) refreshRoom(roomId);
  };
  return (
    <div ref={rootRef} className={styles.view}>
      {listing && error && (
        <ListStateBlock kind="error" name="Rooms" error={error} onCheckAgain={checkAgain} />
      )}
      <RoomsBody
        listing={listing}
        place={place}
        isListDown={error !== null}
        isListFresh={isFresh}
        refreshList={refresh}
        now={now}
        empty={state.empty}
        isStacked={isStacked}
        paneRef={paneRef}
        onListClick={noteScroll}
      />
    </div>
  );
}
