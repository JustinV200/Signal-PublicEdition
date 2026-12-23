// What the sheet holds under its error: loading, the empty state, or the list and the open place.
import type { ReactNode, RefObject } from "react";
import type { RoomsListing } from "../../../api/rooms";
import { EmptyState } from "../../../empty";
import { ListStateBlock } from "../../frame";
import { ListHead } from "./list/ListHead";
import { ListPane } from "./list/ListPane";
import type { OpenPlace } from "./nav";
import { Panes } from "./Panes";
import { PlacePane } from "./places";
import styles from "./rooms.module.css";

interface RoomsBodyProps {
  listing: RoomsListing | null;
  place: OpenPlace | null;
  isListDown: boolean;
  /** False while the rows may be from before the page was opened. */
  isListFresh: boolean;
  refreshList(): void;
  now: number;
  /** The page's empty-state words. */
  empty: ReactNode;
  isStacked: boolean;
  paneRef: RefObject<HTMLDivElement | null>;
  onListClick(): void;
}

// A short list isn't an empty one: the list then shows, with its line saying so.
const isEmptyListing = (listing: RoomsListing) => {
  const { rooms, dms, dmRequests, invites, joining, unchecked } = listing;
  return (
    rooms.length + dms.length + dmRequests.length + invites.length + joining.length === 0 &&
    !unchecked.some((name) => ["rooms", "dms", "invites", "joining"].includes(name))
  );
};

export function RoomsBody(props: RoomsBodyProps) {
  const { listing, place, isListDown, refreshList, now, empty, isStacked } = props;
  if (!listing) return <ListStateBlock kind="loading" name="Rooms" />;
  if (!place && isEmptyListing(listing)) {
    return (
      <div className={styles.nothing}>
        {empty}
        <ListHead open={null} />
      </div>
    );
  }
  const pane = place && (
    <PlacePane
      place={place}
      listing={listing}
      refreshList={refreshList}
      now={now}
      isListDown={isListDown}
      isListFresh={props.isListFresh}
    />
  );
  return (
    <Panes
      list={<ListPane listing={listing} place={place} now={now} isStale={isListDown} />}
      pane={pane}
      empty={
        listing.rooms.length + listing.dms.length === 0 ? (
          empty
        ) : (
          <EmptyState label="No room open">Pick one from the list.</EmptyState>
        )
      }
      isStacked={isStacked}
      paneRef={props.paneRef}
      onListClick={props.onListClick}
    />
  );
}
