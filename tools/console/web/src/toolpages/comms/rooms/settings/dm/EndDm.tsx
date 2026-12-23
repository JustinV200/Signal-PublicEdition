// End a direct message, block its person, unblock them (spec 16, contract Amendment 63).
// Ending and blocking ask first. Blocking here goes through `/dm/end` with `block`, because
// blocking alone would leave the message running.
import { useState } from "react";
import { blockPerson } from "../../../../../api/rooms";
import type { DmRow } from "../../../../../api/rooms";
import { ActionLine, keyedName, look, useRoomAction } from "../../../../../rooms";
import type { RoomAction } from "../../../../../rooms";
import { Button } from "../../../../../ui";
import { closeRoomForGood, currentPlace } from "../../nav";
import { AskFirst } from "../form";
import { ASKS, offered, send } from "./endWords";
import type { Ask } from "./endWords";

function Blocked({ dm, action, unblock }: { dm: DmRow; action: RoomAction; unblock(): void }) {
  return (
    <>
      <p>You blocked {keyedName(dm.person)}.</p>
      <div>
        <Button pending={action.isPending} onClick={unblock}>
          Unblock
        </Button>
      </div>
      <p className={look.hint}>
        They can ask to message you and invite you again.
        {dm.state === "ended" && " This one stays ended."}
      </p>
    </>
  );
}

export function EndDm({ dm, refresh }: { dm: DmRow; refresh(): void }) {
  const [asked, setAsked] = useState<Ask | null>(null);
  const [last, setLast] = useState<Ask | null>(null);
  const action = useRoomAction();
  const asks = offered(dm);
  const name = keyedName(dm.person);

  const confirm = async (ask: Ask) => {
    setAsked(null);
    setLast(ask);
    const lead = ask === "block" ? "Couldn't block" : "Couldn't end it";
    const wasWaiting = dm.state === "waiting";
    const done = await action.run(() => send(ask, dm.id), { lead });
    refresh();
    // A request withdrawn or blocked leaves the list, so it has nothing left to show. Another
    // room may have been opened while this ran: that one stays.
    const open = currentPlace();
    if (done && wasWaiting && open && "room" in open && open.room === dm.id) {
      closeRoomForGood(dm.id);
    }
  };
  const unblock = async () => {
    setLast(null);
    const options = { lead: "Couldn't unblock", done: "Unblocked." };
    await action.run(() => blockPerson(dm.person.key, false), options);
    refresh();
  };

  return (
    <div className={look.field}>
      <div className={look.buttons}>
        {asks.map((ask) => (
          <Button key={ask} pending={action.isPending} onClick={() => setAsked(ask)}>
            {ASKS[ask].yes}
          </Button>
        ))}
      </div>
      {asked && asks.includes(asked) && (
        <AskFirst
          key={asked}
          question={ASKS[asked].question(name)}
          yes={ASKS[asked].yes}
          onNo={() => setAsked(null)}
          onYes={() => void confirm(asked)}
        />
      )}
      <ActionLine action={action} />
      {last === "block" && action.outcome?.kind === "failed" && (
        <p className={look.hint}>They may be blocked already. Check below.</p>
      )}
      {dm.blocked && <Blocked dm={dm} action={action} unblock={() => void unblock()} />}
    </div>
  );
}
