// The Rooms tab: the list, or the room the navigation has open. The shell holds the list's read
// (it also words the tab bar) and passes it here.
import type { ListingView } from "../../rooms";
import { useTicker } from "../../time";
import { Button, Mark } from "../../ui";
import { useNav } from "../nav";
import { PhoneRoom } from "./PhoneRoom";
import { PhoneRoomList } from "./PhoneRoomList";
import styles from "./rooms.module.css";

const TICK_MS = 30_000;

/** The open room, else the list with its read's failure and a way to try again. */
export function RoomsTab({ view }: { view: ListingView }) {
  const { room, openRoom } = useNav();
  const now = useTicker(TICK_MS);
  if (room !== null) return <PhoneRoom key={room} roomId={room} view={view} />;
  const { listing, error, refresh } = view;
  return (
    <div className={`frame ${styles.list}`}>
      {error && (
        <p role="status">
          <Mark shape="half" /> {listing && "Not updating: "}
          {error.error}
          <Button onClick={refresh}>Check again</Button>
        </p>
      )}
      {listing && (
        <PhoneRoomList listing={listing} isStale={error !== null} now={now} onOpen={openRoom} />
      )}
      {!listing && !error && (
        <p role="status">
          <Mark shape="dashedRing" /> Reading rooms…
        </p>
      )}
    </div>
  );
}
