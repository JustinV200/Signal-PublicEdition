// Room full auto: on asks here and then on this PC's desktop; off goes at once.
import { useState } from "react";
import { setAccess } from "../../../../../api/rooms";
import { ActionLine, look, refreshRoom, useRoomAction, WarnText } from "../../../../../rooms";
import { Switch } from "../../../../../ui";
import { AskFirst } from "../form";

const LABEL = "Room full auto";
export const WARNING =
  "Room full auto: the room agent may use every tool on this PC without asking, including " +
  "purchases, sends and deletes. New members joining doesn't turn it off.";
export const INFLUENCE = "What other members write in the room can influence your asks.";
export const QUESTION = "Let the room agent use every tool on this PC without asking?";

export interface FullAutoProps {
  room: string;
  isOn: boolean;
  /** Why it can't be turned on now; null when it can. */
  blockedWhy: string | null;
}

export function FullAuto({ room, isOn, blockedWhy }: FullAutoProps) {
  const action = useRoomAction();
  const [isAsking, setIsAsking] = useState(false);
  const turn = async (on: boolean) => {
    await action.run(() => setAccess(room, { fullAuto: on }), { lead: "Not changed" });
    refreshRoom(room);
  };
  return (
    <>
      <div className={look.line}>
        <span>{LABEL}</span>
        <Switch
          label={LABEL}
          isOn={isOn}
          disabledReason={
            action.isPending ? "working" : isOn ? undefined : (blockedWhy ?? undefined)
          }
          onChange={(on) => (on ? setIsAsking(true) : void turn(false))}
        />
      </div>
      <p className={look.line}>
        <WarnText>{WARNING}</WarnText>
      </p>
      <p className={look.hint}>{INFLUENCE}</p>
      {isAsking && !isOn && (
        <AskFirst
          question={QUESTION}
          yes="Turn on…"
          onNo={() => setIsAsking(false)}
          onYes={() => {
            setIsAsking(false);
            void turn(true);
          }}
        />
      )}
      <ActionLine action={action} usesDialog={!isOn} />
    </>
  );
}
