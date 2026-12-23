// The Agent tab: the shared agent panel with this desktop's code warnings, and the words beside
// the tab's label.
import { AgentThread, isNotBuilt, liveFacts, useRoomPart, useRoomWorking } from "../../../../rooms";
import { Mark } from "../../../../ui";
import type { RoomTab, RoomTabProps } from "../room/types";
import { ListReading } from "../shared/ListReading";
import { CodeWarnings } from "./CodeWarnings";

/** `▶ working` while an ask runs, else `N new`, else `? couldn't check` if the asks can't be read. */
function AgentWords({ room, unread, isStale }: RoomTabProps) {
  const asks = useRoomWorking(room.id);
  // The head can read fine while this part fails, and the asks kept from before may be over.
  const { error } = useRoomPart(room.id, "agent");
  const isLive = liveFacts(room.standing.state).presence;
  // Under `Not updating` the last asks heard of are as stale as the online count.
  if (isLive && !isStale && !error && asks.some((ask) => ask.state === "working")) {
    return (
      <>
        <Mark shape="triangle" /> working
      </>
    );
  }
  // The room list's count, true whatever the part says.
  if (unread && unread.agent > 0) return `${unread.agent} new`;
  return isLive && error && !isNotBuilt(error.error) ? "? couldn't check" : null;
}

function AgentPanel(props: RoomTabProps) {
  const { room, unread, now, blockedWhy, ownerBlockedWhy } = props;
  // The log looks at `unread` once, so it mounts only on a current count.
  if (props.isListFresh === false) return <ListReading what="the agent thread" />;
  return (
    <AgentThread
      room={room}
      unread={unread}
      now={now}
      blockedWhy={blockedWhy}
      ownerBlockedWhy={ownerBlockedWhy}
      isStale={props.isStale}
      warnings={<CodeWarnings room={room} />}
    />
  );
}

const Agent: RoomTab = { id: "agent", label: "Agent", Panel: AgentPanel, Words: AgentWords };

export default Agent;
