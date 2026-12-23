// The room list as the desktop shows it: the shared list with this page's buttons in it.
import type { RoomsListing } from "../../../../api/rooms";
import { look, NOT_BUILT_WORDS, RoomList } from "../../../../rooms";
import { Button } from "../../../../ui";
import { RequestActions } from "../dms/RequestActions";
import InviteActions from "../join/invites";
import { openPlace, openRoom } from "../nav";
import type { OpenPlace } from "../nav";
import { useHeldRooms } from "../recovery";
import styles from "../rooms.module.css";
import { ListHead } from "./ListHead";

interface ListPaneProps {
  listing: RoomsListing;
  /** The pane now showing. */
  place: OpenPlace | null;
  now: number;
  isStale: boolean;
}

export function ListPane({ listing, place, now, isStale }: ListPaneProps) {
  const heldRooms = useHeldRooms();
  const isDmsBuilt = listing.dmsBuilt;
  const newDm = (
    <span className={styles.dmAction}>
      {!isDmsBuilt && <span className={look.reason}>{NOT_BUILT_WORDS}</span>}
      <Button
        offReason={isDmsBuilt ? undefined : NOT_BUILT_WORDS}
        expanded={place?.kind === "newDm"}
        onClick={() => openPlace({ kind: "newDm" })}
      >
        New DM
      </Button>
    </span>
  );
  return (
    <RoomList
      listing={listing}
      openId={place && "room" in place ? place.room : null}
      now={now}
      isStale={isStale}
      onOpen={(room) => openRoom(room)}
      onOpenJoining={(row) => openPlace({ kind: "joining", room: row.room, name: row.name })}
      head={<ListHead open={place?.kind ?? null} />}
      inviteActions={(invite) => <InviteActions invite={invite} />}
      dmRequestActions={(request) => <RequestActions request={request} />}
      dmAction={newDm}
      rowNote={(room) => (heldRooms.includes(room) ? "save its recovery code" : null)}
    />
  );
}
