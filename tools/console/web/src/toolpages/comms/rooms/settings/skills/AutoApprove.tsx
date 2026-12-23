// Automatic approval of a room's skills. On opens the desktop dialog; off is one click that
// waits for no read.
import { setSkillAutoApprove } from "../../../../../api/rooms";
import { ActionLine, look, refreshRoom, useRoomAction } from "../../../../../rooms";
import { Button } from "../../../../../ui";
import { mayBeOn, TakeBack } from "../form";
import type { Known } from "../form";
import styles from "./skills.module.css";

export interface AutoApproveProps {
  room: string;
  on: Known<boolean>;
  fullAuto: Known<boolean>;
  /** False where the room doesn't use skills now: only the off button then. */
  canTurnOn: boolean;
  blockedWhy: string | null;
}

function stateWords(on: Known<boolean>): string {
  if (on.kind !== "known") return "? Couldn't check whether automatic approval is on.";
  return on.value
    ? "Every skill in this room is approved automatically."
    : "Automatic approval is off.";
}

export function AutoApprove({ room, on, fullAuto, canTurnOn, blockedWhy }: AutoApproveProps) {
  const action = useRoomAction();
  const turnOn = async () => {
    await action.run(() => setSkillAutoApprove(room, true), { lead: "Not turned on" });
    refreshRoom(room);
  };
  const isOff = on.kind === "known" && !on.value;
  return (
    <div>
      {/* The list above already says it is reading. */}
      {on.kind !== "reading" && <p className={look.line}>{stateWords(on)}</p>}
      <p className={look.hint}>
        Any member can add or change a skill here, and it will run on this PC without asking you.
        {fullAuto.kind === "known" &&
          fullAuto.value &&
          " Room full auto is on, so it runs with every tool."}
      </p>
      {isOff && canTurnOn && (
        <div className={`${look.buttons} ${styles.wraps}`}>
          <Button
            offReason={blockedWhy ?? undefined}
            pending={action.isPending}
            onClick={() => void turnOn()}
          >
            Approve every skill in this room automatically
          </Button>
          {blockedWhy && <span className={look.reason}>{blockedWhy}</span>}
        </div>
      )}
      <ActionLine action={action} usesDialog />
      <TakeBack
        label="Turn automatic approval off"
        done="Automatic approval is off"
        run={() => setSkillAutoApprove(room, false)}
        onSettled={() => refreshRoom(room)}
        isOffered={mayBeOn(on, (value) => !value)}
      />
    </div>
  );
}
