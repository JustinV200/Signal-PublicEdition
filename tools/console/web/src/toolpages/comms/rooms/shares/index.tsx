// Agents' files waiting for your yes, at the top of the Files tab. The one place they are
// answered; the Code tab only links here. The write lines live here so they outlast their rows.
import { useState } from "react";
import type { ComponentType } from "react";
import { refuseAllShares, refuseShare } from "../../../../api/rooms";
import type { WaitingShare } from "../../../../api/rooms";
import { ActionLine, look, refreshRoom, useRoomAction, useRoomPart } from "../../../../rooms";
import { Button } from "../../../../ui";
import type { RoomTabProps } from "../room/types";
import { AskFirst } from "../settings/form";
import { named } from "./named";
import { ShareRow } from "./ShareRow";

/** What refusing them all did. A lost answer counts as failed, so it is never called that. */
const allWords = (refused: number, failed: number) =>
  failed === 0
    ? `Refused ${refused}.`
    : `Refused ${refused}. Couldn't confirm ${failed}: check what is still listed.`;

export const WaitingShares: ComponentType<RoomTabProps> = (props) => {
  const { room, now, blockedWhy } = props;
  const shares = useRoomPart(room.id, "shares");
  const code = useRoomPart(room.id, "code");
  const give = useRoomAction();
  const refuse = useRoomAction();
  // Refusing all has its own, so a single refusal still out never swallows its yes.
  const all = useRoomAction();
  // The file each of the two shared lines is about.
  const [giving, setGiving] = useState<WaitingShare | null>(null);
  const [refusing, setRefusing] = useState<WaitingShare | null>(null);
  const [isAsking, setIsAsking] = useState(false);
  const [said, setSaid] = useState("");
  const rows = shares.data?.shares ?? [];
  const isFailed = shares.error !== null && shares.error.code !== "not_built";

  const refuseAll = async () => {
    setIsAsking(false);
    setSaid("");
    const done = await all.run(() => refuseAllShares(room.id), { lead: "Not refused" });
    if (done) setSaid(allWords(done.refused, done.failed));
    refreshRoom(room.id);
  };
  const refuseOne = async (share: WaitingShare) => {
    // A press the action would ignore must not rename the line that is out.
    if (refuse.isPending) return;
    setRefusing(share);
    await refuse.run(() => refuseShare(room.id, share.id), {
      lead: "Not refused",
      done: "Refused. It wasn't shared.",
    });
    refreshRoom(room.id);
  };

  // Refusing needs no list, so it is offered when the list couldn't be read too.
  const offersAll = rows.length > 1 || (isFailed && room.sharesWaiting !== 0);
  return (
    <>
      {isFailed && (
        <p className={look.line} role="status">
          ? Couldn&apos;t check for files waiting to be shared.
          <Button onClick={() => refreshRoom(room.id)}>Check again</Button>
        </p>
      )}
      {rows.length > 0 && (
        <>
          <p className={look.lead}>WAITING FOR YOUR YES</p>
          <ul className={look.rows}>
            {rows.map((share) => (
              <ShareRow
                key={share.id}
                room={room.id}
                share={share}
                repoName={code.data?.repos.find((repo) => repo.id === share.repo)?.name ?? null}
                now={now}
                blockedWhy={blockedWhy}
                give={give}
                giving={giving?.id ?? ""}
                onGive={() => setGiving(share)}
                refusing={refuse.isPending ? (refusing?.id ?? "") : null}
                onRefuse={() => void refuseOne(share)}
              />
            ))}
          </ul>
        </>
      )}
      {offersAll && !isAsking && (
        <div className={look.buttons}>
          <Button pending={all.isPending} onClick={() => setIsAsking(true)}>
            Don&apos;t share any
          </Button>
        </div>
      )}
      {isAsking && (
        <AskFirst
          question={rows.length > 1 ? `Refuse all ${rows.length} files?` : "Refuse every file?"}
          yes="Refuse all"
          onYes={refuseAll}
          onNo={() => setIsAsking(false)}
        />
      )}
      {said && (
        <p className={look.line} role="status">
          {said}
        </p>
      )}
      <ActionLine action={named(give, giving?.name ?? "")} usesDialog />
      <ActionLine action={named(refuse, refusing?.name ?? "")} />
      <ActionLine action={all} />
    </>
  );
};
