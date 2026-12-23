// The room agent's panel: its head, Compact and Clear, and the thread's log with the running
// asks and code warnings at its end. The desktop Agent tab and the phone both use it.
// Part of rooms/agent.
import { useMemo } from "react";
import type { ReactNode } from "react";
import type { ThreadProps } from "../chat";
// shortcut: the chat's own helper, imported past its entry, move to words/ when chat is next open.
import { yourLabels } from "../chat/yourLabels";
import { useRoomPart, useRoomWorking } from "../live/useRoomReads";
import look from "../look/look.module.css";
import { useThread } from "../thread/data/useThread";
import { ThreadLog } from "../thread/ThreadLog";
import { liveFacts } from "../words/standingWords";
import { AgentButtons } from "./AgentButtons";
import { AgentEmpty } from "./AgentEmpty";
import { AgentHead } from "./AgentHead";
import { buttonReasons } from "./buttonReasons";
import { useWorkingSaid, WorkingLines } from "./WorkingLines";

export interface AgentThreadProps extends ThreadProps {
  blockedWhy: string | null;
  ownerBlockedWhy: string | null;
  /** Lines for the end of the thread (the desktop passes the code warnings). */
  warnings?: ReactNode;
  /** The phone: no Compact or Clear and nothing to ask with, these words instead. */
  buttonsElsewhere?: string;
  /** The pane says `Not updating`: no ask shows as running. */
  isStale?: boolean;
}

const NONE: never[] = [];

export function AgentThread(props: AgentThreadProps) {
  const { room, unread, now, blockedWhy, ownerBlockedWhy, warnings, buttonsElsewhere } = props;
  const handle = useThread(room.id, "agent", unread?.agent ?? null);
  const part = useRoomPart(room.id, "agent");
  const membersPart = useRoomPart(room.id, "members").data;
  const members = membersPart?.members ?? null;
  const memberKeys = useMemo(() => members?.map((member) => member.key) ?? null, [members]);
  const labels = useMemo(() => yourLabels(members?.find((member) => member.you)), [members]);
  // The running asks come from the store that hears them end, never from the part's own list.
  const working = useRoomWorking(room.id);
  const isLive = liveFacts(room.standing.state).presence && !props.isStale;
  const asks = isLive ? working : NONE;
  const said = useWorkingSaid(asks, room.you.key);
  const isBuilt = part.error?.code !== "not_built";
  const isUnchecked = isLive && isBuilt && part.error !== null && asks.length === 0;
  const reasons = buttonReasons({
    blockedWhy,
    ownerBlockedWhy,
    part,
    canClear: room.you.canAct.clear,
  });

  return (
    <>
      <AgentHead
        room={room}
        part={part}
        members={members}
        kicked={membersPart?.kicked ?? NONE}
        now={now}
        messages={handle.view.messages}
      />
      {buttonsElsewhere === undefined ? (
        <AgentButtons room={room} reasons={reasons} />
      ) : (
        <p className={look.hint}>{buttonsElsewhere}</p>
      )}
      <ThreadLog
        handle={handle}
        room={room.id}
        thread="agent"
        you={room.you.key}
        memberKeys={memberKeys}
        yourLabels={labels}
        unread={unread?.agent ?? null}
        now={now}
        empty={
          <AgentEmpty
            room={room}
            isBuilt={isBuilt}
            canAskBelow={buttonsElsewhere === undefined}
            lastClear={part.data?.lastClear ?? null}
            now={now}
          />
        }
        tail={
          <>
            <WorkingLines asks={asks} you={room.you.key} />
            {isUnchecked && <p className={look.line}>? Couldn&apos;t check for running asks.</p>}
            {warnings}
          </>
        }
      />
      <span className="sr-only" role="status">
        {said}
      </span>
    </>
  );
}
