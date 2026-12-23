// The room agent's commands as one of the composer's two sources, with the question Clear asks.
// Who may Compact or Clear is the agent panel's own rule (rooms/agent).
import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { look, useRoomPart } from "../../../../../rooms";
import { buttonReasons, clearQuestion } from "../../../../../rooms/agent";
import { commandGroup } from "../../../../../shell/home/composer";
import { ConfirmInPlace } from "../../../../../ui";
import { openTab } from "../../nav";
import type { RoomComposerProps } from "../../room/types";
import type { RoomSource } from "../parts";
import { createAsk } from "./ask";
import { commandRows } from "./rows";
import { commandRefusal, runRoomCommand } from "./run";

const GROUP_TITLE = "COMMANDS · Room agent";

/** The commands of `props.room`; `question` is what they ask above the box (Clear). */
export function useRoomCommands(props: RoomComposerProps): RoomSource & { question: ReactNode } {
  const { room, blockedWhy, ownerBlockedWhy } = props;
  const hasAgent = room.kind !== "dm" && room.mode !== "chat_only";
  const part = useRoomPart(room.id, hasAgent ? "agent" : null);
  const [isAsking, setAsking] = useState(false);
  const [ask] = useState(() => createAsk(setAsking));
  // Leaving the room or the tab is a No: the box unlocks and keeps what was typed.
  useEffect(() => () => ask.answer(false), [ask]);

  const { canAct } = room.you;
  const reasons = buttonReasons({ blockedWhy, ownerBlockedWhy, part, canClear: canAct.clear });
  const rows = commandRows({ hasAgent, reasons, canSettings: canAct.settings });

  return {
    status: "ready",
    error: null,
    reload: () => {},
    groups: (list, query) => {
      // A direct message lists none; `find` still knows them, so a typed one is refused.
      if (list !== "slash" || room.kind === "dm") return [];
      const group = commandGroup(GROUP_TITLE, rows, query);
      const act = { words: "opens Settings", run: () => openTab(room.id, "settings") };
      const items = group.items.map((item) =>
        item.name === "model" && item.disabledReason === null ? { ...item, act } : item,
      );
      return [{ ...group, items }];
    },
    find: (name) =>
      rows.filter((row) => row.name === name).map((row) => ({ label: "Room command", row })),
    line: (message) => (commandRefusal(message, rows) === null ? message.row.description : null),
    run: (message) => runRoomCommand(message, { room: room.id, rows, ask: ask.open }),
    // A held Enter can't answer it: ConfirmInPlace drops the repeats.
    question: isAsking ? (
      <div className={look.buttons}>
        <ConfirmInPlace
          question={clearQuestion(room)}
          onYes={() => ask.answer(true)}
          onNo={() => ask.answer(false)}
        />
      </div>
    ) : null,
  };
}
