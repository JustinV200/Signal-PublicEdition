// Compact and Clear. Each says what it will do before it happens: Compact in a line beside it,
// Clear (which can't be undone) in a question. One action for the pair, so a second press sends
// nothing, and no Retry: a second Clear could wipe new asks. Part of rooms/agent.
import { useState } from "react";
import { clearThread, compactThread } from "../../api/rooms";
import type { RoomHead, RoomsResult } from "../../api/rooms";
import { Button, ConfirmInPlace } from "../../ui";
import { ActionLine } from "../act/ActionLine";
import type { RunOptions } from "../act/outcomeOf";
import { useRoomAction } from "../act/useRoomAction";
import { refreshRoom } from "../live/useRoomReads";
import look from "../look/look.module.css";
import { refreshThread } from "../thread/data/useThread";
import { clearQuestion } from "./buttonReasons";
import type { ButtonReasons } from "./buttonReasons";

const COMPACT_DOES =
  "Compact: the room agent then sees only the last few messages of this thread from before it. " +
  "Nothing is deleted.";

const COMPACT = { lead: "Not compacted", done: "Compacted. The note is in Chat." };
const CLEAR = { lead: "Not cleared", done: "Cleared. The old thread is in log/archive/." };

export interface AgentButtonsProps {
  room: RoomHead;
  reasons: ButtonReasons;
}

export function AgentButtons({ room, reasons }: AgentButtonsProps) {
  const action = useRoomAction();
  const [isAsking, setAsking] = useState(false);
  const { compact, clear } = reasons;

  // Read again whatever the answer: after a lost reply the thread is what tells.
  const send = async (call: () => Promise<RoomsResult<object>>, options: RunOptions) => {
    await action.run(call, options);
    refreshThread(room.id, "agent");
    refreshThread(room.id, "chat");
    refreshRoom(room.id, ["agent"]);
  };

  // The question takes both buttons' place, and goes if Clear stops being allowed meanwhile.
  const showsQuestion = isAsking && (clear === null || action.isPending);
  return (
    <>
      <div className={look.buttons}>
        {showsQuestion ? (
          <ConfirmInPlace
            question={clearQuestion(room)}
            onYes={async () => {
              await send(() => clearThread(room.id), CLEAR);
              setAsking(false);
            }}
            onNo={() => setAsking(false)}
          />
        ) : (
          <>
            <Button
              pending={action.isPending}
              disabledReason={compact ?? undefined}
              onClick={() => void send(() => compactThread(room.id), COMPACT)}
            >
              Compact
            </Button>
            <Button
              // The same reason twice reads as a fault: it is said once, beside Compact.
              disabledReason={clear === compact ? undefined : (clear ?? undefined)}
              quietReason={action.isPending ? "Working…" : (clear ?? undefined)}
              onClick={() => {
                action.clear();
                setAsking(true);
              }}
            >
              Clear
            </Button>
          </>
        )}
      </div>
      {compact === null && !showsQuestion && <p className={look.hint}>{COMPACT_DOES}</p>}
      <ActionLine action={action} />
    </>
  );
}
