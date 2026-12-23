// The contract between the room pane and what plugs into it: tabs, stack cards, the composer.
import type { ComponentType } from "react";
import type { RoomHead, RoomsListing, ThreadName, Unread } from "../../../../api/rooms";
import type { RoomTabId } from "../nav";

export interface RoomTabProps {
  /** Live: presence is already applied. */
  room: RoomHead;
  unread: Unread | null;
  now: number;
  /** The pane says `Not updating`: nothing shows as happening now. */
  isStale?: boolean;
  /** Why nothing can be written here now (writeBlock); null when it can. */
  blockedWhy: string | null;
  /** The owner hasn't saved the recovery code: owner-only actions show this. */
  ownerBlockedWhy: string | null;
  listing: RoomsListing;
  /** False while `unread` may be from before the page was opened; a thread waits for it. */
  isListFresh?: boolean;
  refreshList(): void;
}

export interface RoomTab {
  id: RoomTabId;
  label: string;
  Panel: ComponentType<RoomTabProps>;
  /** The small words after the label. Renders text or null. Mounted while the panel is closed too. */
  Words?: ComponentType<RoomTabProps>;
}

export interface StackCardProps extends RoomTabProps {
  /** The request's or suggestion's id; "" for the cards there is one of. */
  id: string;
}

export interface RoomComposerProps extends RoomTabProps {
  thread: ThreadName;
  /** `${room.id}:${thread}`: the composer keeps the draft under it. */
  draftKey: string;
}
