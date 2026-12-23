// One open code: its public half, who made it, the time left and Revoke.
import { useState } from "react";
import { revokeCode } from "../../../../../api/rooms";
import type { JoinCode } from "../../../../../api/rooms";
import { ActionLine, keyedName, look, refreshRoom, useRoomAction } from "../../../../../rooms";
import { Button, ConfirmInPlace } from "../../../../../ui";
import { maskedCode, revokeQuestion } from "./codeWords";

interface CodeRowProps {
  room: string;
  code: JoinCode;
  youKey: string;
  left: string;
  /** Null when you may not revoke: the reason is beside `Make a code`. */
  revoke: { offReason: string | null } | null;
  onRevoked(): void;
}

export function CodeRow({ room, code, youKey, left, revoke, onRevoked }: CodeRowProps) {
  const [isAsking, setIsAsking] = useState(false);
  const action = useRoomAction();
  const yes = async () => {
    const done = await action.run(() => revokeCode(room, code.id), { lead: "Couldn't revoke" });
    if (done) onRevoked();
    refreshRoom(room, ["codes"]);
    setIsAsking(false);
  };
  const by = code.author.key === youKey ? "you" : keyedName(code.author);
  return (
    <li data-code={code.id}>
      <code>{maskedCode(code)}</code>
      <span>
        by {by} · {left}
        {code.uses !== null && ` · used ${code.uses} ${code.uses === 1 ? "time" : "times"}`}
      </span>
      <div className={`${look.acts} ${look.under}`}>
        {revoke && !isAsking && (
          <Button
            offReason={revoke.offReason ?? undefined}
            pending={action.isPending}
            onClick={() => setIsAsking(true)}
          >
            Revoke
          </Button>
        )}
        {isAsking && (
          <ConfirmInPlace
            question={revokeQuestion(code)}
            onYes={yes}
            onNo={() => setIsAsking(false)}
          />
        )}
      </div>
      <div className={look.flag}>
        <ActionLine action={action} />
      </div>
    </li>
  );
}
