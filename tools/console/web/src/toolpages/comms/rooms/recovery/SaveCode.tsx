// The code itself, the tick that says it's saved, and Done. Done is the only thing that tells
// the daemon, or this page, to let a code go.
import { useRef, useState } from "react";
import { saveRecoveryCode } from "../../../../api/rooms";
import { look, refreshRoom, useRoomAction } from "../../../../rooms";
import { Button, CopyButton } from "../../../../ui";
import { openRoom, useStillHere } from "../nav";
import { releaseRecoveryCode } from "./held";
import type { ShownCode } from "./held";

/** Done's one request: the key that came with the code shown. With none there's nothing to say. */
export async function tellSaved(key: string | null, send: (key: string) => Promise<unknown>) {
  if (key !== null) await send(key);
}

/** How to keep the code. `isOnlyHere`: no key came with it, so the daemon has no copy. */
export function KeepAdvice({ isOnlyHere }: { isOnlyHere: boolean }) {
  return (
    <p className={look.hint}>
      Keep it offline, like a 2FA backup code. You need it to hand the room over, step down or leave
      as owner, or to replace a stolen key. Signal doesn&apos;t show it again after Done.
      {isOnlyHere && " Only this window has it: closing or reloading it loses the code."}
    </p>
  );
}

export function SaveCode(props: { room: string; shown: ShownCode; refreshList(): void }) {
  const { room, shown, refreshList } = props;
  const [isSaved, setIsSaved] = useState(false);
  const action = useRoomAction();
  const mark = useStillHere();
  const isDone = useRef(false);

  const done = async () => {
    if (isDone.current) return;
    isDone.current = true;
    const stillHere = mark();
    const { code, key } = shown;
    // The result is dropped on purpose, so there's no ActionLine (Amendment 2): the panel closes
    // however this goes, and a code the daemon still holds brings its card back.
    await tellSaved(key, (sent) => action.run(() => saveRecoveryCode(room, sent), { lead: "" }));
    releaseRecoveryCode(room, code);
    refreshRoom(room);
    refreshList();
    if (stillHere()) openRoom(room, { tab: "members", focus: "make-code" });
  };

  return (
    <div className={look.form}>
      <p className={look.bigCode}>{shown.code}</p>
      <div className={look.buttons}>
        <CopyButton text={shown.code} />
      </div>
      <KeepAdvice isOnlyHere={shown.key === null} />
      <label className={look.check}>
        <input
          type="checkbox"
          checked={isSaved}
          onChange={(event) => setIsSaved(event.target.checked)}
        />
        I&apos;ve saved it somewhere safe
      </label>
      <div className={look.buttons}>
        <Button
          primary
          awaitsInput={!isSaved}
          quietReason={isSaved ? undefined : "tick I've saved it first"}
          pending={action.isPending}
          onClick={done}
        >
          Done
        </Button>
      </div>
    </div>
  );
}
