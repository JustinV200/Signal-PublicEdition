// Relaying for members: it opens a port on this PC to the internet, so turning it on asks here
// (no desktop dialog exists for it). Turning it off never waits for anything.
import { useState } from "react";
import { setMemberRelay } from "../../../../../api/rooms";
import { ActionLine, look, refreshRoom, useRoomAction } from "../../../../../rooms";
import { Mark, Switch } from "../../../../../ui";
import { AskFirst, knownOf, mayBeOn, NotKnown, TakeBack } from "../form";
import type { SectionProps } from "../parts";
import { relayStatus } from "./relayWords";

const HINT =
  "Carries members on strict networks. Your PC sees their addresses but never logs or passes " +
  "them on.";
const QUESTION =
  "This opens a port on this PC to the internet for this room's members. Turn it on?";

export function RelaySection({ room, settings, blockedWhy }: SectionProps) {
  const known = knownOf(settings, "relay");
  const action = useRoomAction();
  const [isAsking, setIsAsking] = useState(false);
  const relay = known.kind === "known" ? known.value : null;
  const status = relay && relayStatus(relay);
  const reread = () => refreshRoom(room.id);
  const turn = async (on: boolean) => {
    await action.run(() => setMemberRelay(room.id, on), { lead: "Not changed" });
    reread();
  };
  return (
    <div className={look.field}>
      <NotKnown known={known} what="the relay" onRetry={reread} />
      {relay && (
        <div className={look.line}>
          <span>Relay for this room</span>
          <Switch
            label="Relay for this room"
            isOn={relay.on}
            disabledReason={
              action.isPending ? "working" : relay.on ? undefined : (blockedWhy ?? undefined)
            }
            onChange={(on) => (on ? setIsAsking(true) : void turn(false))}
          />
        </div>
      )}
      {relay && !relay.on && blockedWhy && <p className={look.reason}>{blockedWhy}</p>}
      <p className={look.hint}>{HINT}</p>
      {isAsking && relay && !relay.on && (
        <AskFirst
          question={QUESTION}
          yes="Turn relay on"
          onNo={() => setIsAsking(false)}
          onYes={() => {
            setIsAsking(false);
            void turn(true);
          }}
        />
      )}
      {status && (
        // Not a flex line: a long status would wrap under its mark.
        <p className={look.hint} role="status">
          <Mark shape={status.shape} /> {status.words}
        </p>
      )}
      <ActionLine action={action} />
      <TakeBack
        label="Stop relaying"
        done="Relaying is off."
        isOffered={!relay && mayBeOn(known, (value) => !value.on)}
        run={() => setMemberRelay(room.id, false)}
        onSettled={reread}
      />
      {relay && <p className={look.hint}>Relay limits: Not available yet</p>}
    </div>
  );
}
