// `Make a code`: pick how long it lasts, then make it.
import { useState } from "react";
import { createCode } from "../../../../../api/rooms";
import { ActionLine, look, refreshRoom, useRoomAction } from "../../../../../rooms";
import { Button } from "../../../../../ui";
import { newCodes } from "./newCode";

const LIFETIMES = [
  [900, "15 min"],
  [3600, "1 h"],
  [86400, "24 h"],
] as const;

export function MakeCode({ room, offReason }: { room: string; offReason: string | null }) {
  const [isOpen, setIsOpen] = useState(false);
  const [seconds, setSeconds] = useState<900 | 3600 | 86400>(86400);
  const action = useRoomAction();
  const make = async () => {
    await action.run(
      async () => {
        const result = await createCode(room, seconds);
        // Kept here, not after `run`: the pane may have closed by now.
        if (result.kind === "done" && result.code) newCodes.set(room, result);
        return result;
      },
      { lead: "Couldn't make a code" },
    );
    refreshRoom(room, ["codes"]);
  };
  return (
    <div className={look.section}>
      <div className={look.buttons}>
        <Button
          offReason={offReason ?? undefined}
          expanded={isOpen}
          onClick={() => setIsOpen(!isOpen)}
        >
          Make a code
        </Button>
        {offReason && <span className={look.reason}>{offReason}</span>}
      </div>
      {isOpen && !offReason && (
        <fieldset className={look.buttons}>
          <legend className={look.hint}>Expires in</legend>
          {LIFETIMES.map(([value, label]) => (
            <label key={value} className={look.check}>
              <input
                type="radio"
                name={`code-life-${room}`}
                checked={seconds === value}
                onChange={() => setSeconds(value)}
              />
              {label}
            </label>
          ))}
          <Button primary pending={action.isPending} onClick={() => void make()}>
            Make code
          </Button>
        </fieldset>
      )}
      <ActionLine action={action} />
    </div>
  );
}
