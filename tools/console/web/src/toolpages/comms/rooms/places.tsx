// Place kind -> pane: the only registry of panes.
import type { RoomsListing } from "../../../api/rooms";
import { plainName } from "../../../rooms";
import CreatePane from "./create";
import NewDmPane from "./dms";
import { JoiningPane, JoinPane } from "./join";
import type { OpenPlace } from "./nav";
import { OptInPane } from "./optin";
import { RecoveryPane } from "./recovery";
import { RoomPane } from "./room/RoomPane";

export type { PlaceProps } from "./nav";

interface PlacePaneProps {
  place: OpenPlace;
  listing: RoomsListing;
  refreshList(): void;
  now: number;
}

/** One key per kind and room, so a pane never keeps another's state. */
export function placeKey(place: OpenPlace): string {
  return "room" in place ? `${place.kind}:${place.room}` : place.kind;
}

function pane(place: Exclude<OpenPlace, { kind: "room" }>, rest: Omit<PlacePaneProps, "place">) {
  switch (place.kind) {
    case "create":
      return ["New room", <CreatePane place={place} {...rest} />] as const;
    case "join":
      return ["Join with a code", <JoinPane place={place} {...rest} />] as const;
    case "joining":
      return [`Joining ${plainName(place.name)}`, <JoiningPane place={place} {...rest} />] as const;
    case "recovery":
      return [
        `Recovery code for ${plainName(place.name)}`,
        <RecoveryPane place={place} {...rest} />,
      ] as const;
    case "optIn":
      return [`Opt in to ${plainName(place.name)}`, <OptInPane place={place} {...rest} />] as const;
    case "newDm":
      return ["New direct message", <NewDmPane place={place} {...rest} />] as const;
  }
}

export function PlacePane(props: PlacePaneProps & { isListDown: boolean; isListFresh: boolean }) {
  const { place, isListDown, isListFresh, ...rest } = props;
  if (place.kind === "room") {
    return (
      <RoomPane
        key={placeKey(place)}
        room={place.room}
        isListDown={isListDown}
        isListFresh={isListFresh}
        {...rest}
      />
    );
  }
  const [label, body] = pane(place, rest);
  return (
    <section key={placeKey(place)} aria-label={label} className="anim-rise">
      {body}
    </section>
  );
}
