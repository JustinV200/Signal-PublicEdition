// An open room once its head is read: head line, standing, cards, tabs, panel and composer.
import { useId } from "react";
import type { ReactNode } from "react";
import { useRoomPart, writeBlock } from "../../../../../rooms";
import RoomComposer from "../../composer";
import RoomQuestion from "../../composer/question";
import { dmBlock } from "../../dms/dmWords";
import { DmStanding } from "../../dms/DmStanding";
import { useNav } from "../../nav";
import { useHeldCode } from "../../recovery";
import { HeadLine } from "../HeadLine";
import { NeedsStack } from "../NeedsStack";
import styles from "../room.module.css";
import { roomTitle, rowFor } from "./roomRow";
import { panelId, RoomTabs, TABS, tabId } from "../RoomTabs";
import { StandingBlock } from "../StandingBlock";
import { shownTabs } from "../tabs";
import type { RoomTabProps } from "../types";

type RoomBodyProps = Pick<
  RoomTabProps,
  "room" | "unread" | "now" | "listing" | "isListFresh" | "refreshList"
> & {
  /** Says the room's reads are failing, under the head line. */
  stale: ReactNode;
};

export function RoomBody({ stale, ...props }: RoomBodyProps) {
  const { room, listing, now } = props;
  const base = useId();
  const { tabs } = useNav();
  const hasHeldCode = useHeldCode(room.id) !== null;
  const dm = room.dm ?? rowFor(listing, room.id).dm;
  // Only a room that stopped sharing files needs the read, to see whether a copy is left.
  const isMovedDown = room.kind === "room" && room.mode !== "full_trust";
  const files = useRoomPart(room.id, isMovedDown ? "files" : null);
  // Hidden only when the read says there's no copy; a failed read can't say that.
  const hasFiles = files.data ? files.data.rows.length > 0 : files.error !== null;
  const shown = shownTabs(room, dm, hasFiles);
  const asked = tabs[room.id] ?? "chat";
  const open = shown.includes(asked) ? asked : "chat";
  const isUnsaved = room.you.role === "owner" && (room.recoveryCodeWaiting || hasHeldCode);
  const isStale = Boolean(stale);
  const tabProps: RoomTabProps = {
    ...props,
    isStale,
    // A direct message's standing is always normal; its own state decides.
    blockedWhy: room.dm ? dmBlock(room.dm) : writeBlock(room.standing),
    ownerBlockedWhy: isUnsaved ? "Save your recovery code first" : null,
  };
  const { Panel } = TABS[open];
  const thread = open === "chat" || open === "agent" ? open : null;
  const draftKey = `${room.id}:${thread}`;
  return (
    <section className={styles.pane} aria-label={roomTitle(listing, room.id, room)}>
      {/* First child: the composer's popup measures from it. */}
      <div className={styles.headWrap}>
        <HeadLine head={room} dm={dm} now={now} isStale={isStale} />
        {stale}
      </div>
      {room.dm ? <DmStanding dm={room.dm} /> : <StandingBlock head={room} now={now} />}
      <NeedsStack {...tabProps} />
      <RoomTabs base={base} shown={shown} open={open} tabProps={tabProps} />
      <div role="tabpanel" id={panelId(base)} aria-labelledby={tabId(base, open)}>
        <Panel key={open} {...tabProps} />
      </div>
      {thread && <RoomComposer key={draftKey} draftKey={draftKey} thread={thread} {...tabProps} />}
      <RoomQuestion {...tabProps} />
    </section>
  );
}
