// The room list both apps show (spec 4): invites, join requests, your pending joins, rooms,
// then direct messages. Alt+Up and Alt+Down step through rooms and DMs.
import { useRef } from "react";
import type { KeyboardEvent, ReactNode } from "react";
import type { DmRequest, InviteRow, JoiningRow, RoomsListing } from "../../api/rooms";
import { StateTag, useIsHeld, useSteadyOrder } from "../../ui";
import look from "../look/look.module.css";
import { RoomName } from "../people/RoomName";
import { DmRequestCard } from "./DmRequestCard";
import { DmRowButton } from "./DmRowButton";
import { inOrder, sortRooms, stepRoom } from "./groups";
import { InviteCard } from "./InviteCard";
import { JoiningRowButton } from "./JoiningRowButton";
import styles from "./list.module.css";
import { RoomRowButton } from "./RoomRowButton";

export interface RoomListProps {
  listing: RoomsListing;
  /** The open room's id, or a joining room's; null for none. */
  openId: string | null;
  now: number;
  /** The list isn't updating: rows drop who is online and keep their stored counts. */
  isStale?: boolean;
  onOpen(room: string): void;
  onOpenJoining(row: JoiningRow): void;
  /** The two buttons above the groups; the phone passes nothing. */
  head?: ReactNode;
  /** An invite's buttons; the phone passes its `Do this at your PC.` line. */
  inviteActions(invite: InviteRow): ReactNode;
  /** A message request's buttons; the phone passes none and lists no requests. */
  dmRequestActions?(request: DmRequest): ReactNode;
  /** Beside DIRECT MESSAGES. */
  dmAction?: ReactNode;
  /** One more flag for a room's row, in words. */
  rowNote?(room: string): string | null;
}

/** A list that may be short says so, even when it shows nothing. */
const SHORT_LISTS = [
  ["rooms", "Couldn't load every room."],
  ["dms", "Couldn't load your direct messages."],
  ["invites", "Couldn't load your invites."],
  ["joining", "Couldn't load every room you're joining."],
] as const;

/** One line for each short list; a short `rooms` already covers the joins. */
function ShortLines({ unchecked }: { unchecked: RoomsListing["unchecked"] }) {
  return SHORT_LISTS.filter(
    ([name]) => unchecked.includes(name) && !(name === "joining" && unchecked.includes("rooms")),
  ).map(([name, words]) => (
    <p key={name} className={look.hint} role="status">
      {words}
    </p>
  ));
}

/** A group's eyebrow, with an optional control beside it. */
function GroupHead({ title, action }: { title: string; action?: ReactNode }) {
  return (
    <div className={look.eyebrow}>
      <h3 className="hud-label">{title}</h3>
      {action}
    </div>
  );
}

/** `<nav aria-label="Rooms">` with every group that has rows. */
export function RoomList(props: RoomListProps) {
  const { listing, openId, now, onOpen, onOpenJoining, dmAction } = props;
  const navRef = useRef<HTMLElement>(null);
  const sorted = sortRooms(listing.rooms);
  const ids = useSteadyOrder(
    sorted.map((row) => row.id),
    useIsHeld(navRef),
  );
  const rooms = inOrder(ids, sorted);
  const toVote = rooms.filter((row) => (row.toVote ?? 0) > 0);
  const { dms, invites, joining } = listing;
  const requests = props.dmRequestActions ? listing.dmRequests : [];
  const hasDms = dms.length > 0 || (Boolean(dmAction) && rooms.length > 0);

  const step = (event: KeyboardEvent) => {
    if (!event.altKey || (event.key !== "ArrowUp" && event.key !== "ArrowDown")) return;
    event.preventDefault();
    const order = [...rooms, ...dms].map((row) => row.id);
    const next = stepRoom(order, openId, event.key === "ArrowUp" ? -1 : 1);
    if (next === null) return;
    onOpen(next);
    const found = navRef.current?.querySelectorAll<HTMLElement>("[data-step]") ?? [];
    [...found].find((element) => element.dataset.room === next)?.focus();
  };

  return (
    <nav ref={navRef} aria-label="Rooms" onKeyDown={step}>
      {props.head}
      <ShortLines unchecked={listing.unchecked} />
      {invites.length > 0 && <GroupHead title="Invites" />}
      {invites.map((invite) => (
        <InviteCard
          key={invite.invite}
          invite={invite}
          now={now}
          actions={props.inviteActions(invite)}
        />
      ))}
      {toVote.length > 0 && <GroupHead title="Join requests" />}
      {toVote.map((row) => (
        <button key={row.id} type="button" className={styles.row} onClick={() => onOpen(row.id)}>
          <span className={styles.name}>
            <RoomName name={row.name} />
          </span>
          <StateTag shape="diamond" word={`${row.toVote} to vote`} isStrong />
        </button>
      ))}
      {joining.length > 0 && <GroupHead title="Joining" />}
      {joining.map((row) => (
        <JoiningRowButton
          key={row.room}
          row={row}
          isOpen={row.room === openId}
          onOpen={onOpenJoining}
        />
      ))}
      {rooms.length > 0 && <GroupHead title="Rooms" />}
      {rooms.map((row) => (
        <RoomRowButton
          key={row.id}
          row={row}
          isOpen={row.id === openId}
          now={now}
          note={props.rowNote?.(row.id) ?? null}
          isStale={props.isStale}
          onOpen={onOpen}
        />
      ))}
      {requests.length > 0 && <GroupHead title="Message requests" />}
      {requests.map((request) => (
        <DmRequestCard
          key={`${request.person.key}:${request.room.id}`}
          request={request}
          actions={props.dmRequestActions?.(request)}
        />
      ))}
      {hasDms && <GroupHead title="Direct messages" action={dmAction} />}
      {/* No invitation to do what `New DM` says isn't there yet. */}
      {hasDms && dms.length === 0 && listing.dmsBuilt && !listing.unchecked.includes("dms") && (
        <p className={look.hint}>Message anyone you share a room with.</p>
      )}
      {dms.length > 0 && (
        <p className={look.hint}>No unread counts or notifications for these yet.</p>
      )}
      {dms.map((dm) => (
        <DmRowButton
          key={dm.id}
          dm={dm}
          isOpen={dm.id === openId}
          now={now}
          isStale={props.isStale}
          onOpen={onOpen}
        />
      ))}
    </nav>
  );
}
