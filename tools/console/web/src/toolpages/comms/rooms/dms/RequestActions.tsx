// A message request's buttons, in its list row. Accept opens the message; Block asks first.
// Nothing declines one: left alone, the sender is told nothing.
import { useState } from "react";
import type { ReactNode } from "react";
import { blockPerson, openDm } from "../../../../api/rooms";
import type { DmRequest } from "../../../../api/rooms";
import { ActionLine, keyedName, look, useRoomAction } from "../../../../rooms";
import { Button } from "../../../../ui";
import { openRoom, useStillHere } from "../nav";
import { AskFirst } from "../settings/form";
import { BLOCK_REQUEST_QUESTION } from "./dmWords";

export function RequestActions({ request }: { request: DmRequest }): ReactNode {
  const accept = useRoomAction();
  const block = useRoomAction();
  const [isAsking, setIsAsking] = useState(false);
  const mark = useStillHere();
  const { key } = request.person;
  const isBusy = accept.isPending || block.isPending;

  const onAccept = async () => {
    const stillHere = mark();
    const done = await accept.run(() => openDm(key), { lead: "Couldn't accept" });
    if (done?.room && stillHere()) openRoom(done.room);
  };
  const onBlock = () => {
    setIsAsking(false);
    void block.run(() => blockPerson(key, true), { lead: "Not blocked" });
  };

  return (
    <>
      {isAsking ? (
        <AskFirst
          question={BLOCK_REQUEST_QUESTION(keyedName(request.person))}
          yes="Block"
          onYes={onBlock}
          onNo={() => setIsAsking(false)}
        />
      ) : (
        <>
          <Button pending={accept.isPending} onClick={() => !isBusy && void onAccept()}>
            Accept
          </Button>
          <Button pending={block.isPending} onClick={() => !isBusy && setIsAsking(true)}>
            Block
          </Button>
          <span className={look.hint}>Leaving it alone tells them nothing.</span>
        </>
      )}
      <ActionLine action={accept} />
      <ActionLine action={block} />
    </>
  );
}
