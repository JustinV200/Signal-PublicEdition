// The DM's shared folder (spec 16): on only when both said yes. Sharing asks first; taking it
// back never does.
import { useState } from "react";
import { setDmFolder } from "../../../../../api/rooms";
import type { DmRow } from "../../../../../api/rooms";
import { ActionLine, keyedName, look, useRoomAction } from "../../../../../rooms";
import { Button, visiblePath } from "../../../../../ui";
import { folderWords, shareQuestion, STOP_HINT } from "../../dms/dmWords";
import { AskFirst, TakeBack } from "../form";

export function Folder({ dm, refresh }: { dm: DmRow; refresh(): void }) {
  const [isAsking, setIsAsking] = useState(false);
  const sharing = useRoomAction();
  const name = keyedName(dm.person);
  const path = dm.filesFolder === null ? "" : visiblePath(dm.filesFolder);
  const isOffered = !dm.you && !dm.folder;
  const share = async () => {
    setIsAsking(false);
    await sharing.run(() => setDmFolder(dm.id, true), { lead: "Couldn't share a folder" });
    refresh();
  };
  return (
    <div className={look.field}>
      <p>{folderWords(dm, name, path)}</p>
      {isOffered && (
        <div>
          <Button pending={sharing.isPending} onClick={() => setIsAsking(true)}>
            Share a folder
          </Button>
        </div>
      )}
      {isAsking && isOffered && (
        <AskFirst
          question={shareQuestion(name, dm.them, path)}
          yes="Share a folder"
          onNo={() => setIsAsking(false)}
          onYes={() => void share()}
        />
      )}
      <ActionLine action={sharing} />
      <TakeBack
        label={dm.folder ? "Stop sharing" : "Take it back"}
        done="Not sharing."
        run={() => setDmFolder(dm.id, false)}
        onSettled={refresh}
        isOffered={dm.you || dm.folder}
      />
      {dm.folder && <p className={look.hint}>{STOP_HINT}</p>}
    </div>
  );
}
