// One file in the room's list. Its path, its author's name, its agent's label and the note are
// other people's text: hidden characters marked, isolated, never markup. What goes back to the
// server is the untouched path.
import { useRef, useState } from "react";
import { openRoomFile, showRoomFile } from "../../../../api/rooms";
import type { RoomFile } from "../../../../api/rooms";
import { ActionLine, look, SaidName, useRoomAction } from "../../../../rooms";
import { Button, formatSize, Mark, visiblePath } from "../../../../ui";
import { READY } from "../settings/form";
import { fileState } from "./fileWords";
import styles from "./files.module.css";
import { SETTLE_MS } from "./useListChange";

const LABEL_CHARS = 80;
const OUT_WHY = "You're no longer in this room; open it from the folder yourself";

export interface FileRowProps {
  room: string;
  file: RoomFile;
  now: number;
  /** Your own key. */
  you: string;
  /** You've left, were removed or the room ended. */
  isOut: boolean;
}

/** The path as one isolated line, the folders before the name quieter. */
function FilePath({ path }: { path: string }) {
  const shown = visiblePath(path);
  const cut = shown.lastIndexOf("/") + 1;
  return (
    <bdi dir="ltr" className={`${look.name} ${styles.path}`}>
      <span className={styles.folders}>{shown.slice(0, cut)}</span>
      {shown.slice(cut)}
    </bdi>
  );
}

function Author({ file, you }: { file: RoomFile; you: string }) {
  const label = file.agent && visiblePath(file.agent.slice(0, LABEL_CHARS));
  return (
    <>
      <span>by {file.author.key === you ? "you" : <SaidName who={file.author} />}</span>
      {label && (
        <span className={styles.path}>
          shared by their agent: “<bdi>{label}</bdi>
          {file.agent!.length > LABEL_CHARS && "…"}”
        </span>
      )}
    </>
  );
}

export function FileRow({ room, file, now, you, isOut }: FileRowProps) {
  const action = useRoomAction();
  // Which button was pressed: only that one says it's working.
  const [pressed, setPressed] = useState<typeof openRoomFile | null>(null);
  const state = fileState(file, now);
  // A double click, or a second press while a slow app is still coming up, would open it twice.
  const answeredAt = useRef(0);
  const press = async (call: typeof openRoomFile, lead: string, done: string) => {
    if (action.isPending || Date.now() - answeredAt.current < SETTLE_MS) return;
    setPressed(() => call);
    await action.run(() => call(room, file.path), { lead, done });
    answeredAt.current = Date.now();
  };
  const named = visiblePath(file.path);
  const off = isOut ? OUT_WHY : undefined;
  return (
    <li>
      <span className={look.tag}>
        <Mark shape={state.shape} /> {state.words}
      </span>
      <FilePath path={file.path} />
      {READY.fileOpen && file.state === "synced" && (
        <span className={look.acts}>
          {!file.executable && (
            <Button
              offReason={off}
              pending={action.isPending && pressed === openRoomFile}
              ariaLabel={`Open ${named}`}
              onClick={() => void press(openRoomFile, "Not opened", "Opened on this PC.")}
            >
              Open
            </Button>
          )}
          <Button
            offReason={off}
            pending={action.isPending && pressed === showRoomFile}
            ariaLabel={`Show in folder ${named}`}
            onClick={() => void press(showRoomFile, "Not shown", "Shown in its folder.")}
          >
            Show in folder
          </Button>
        </span>
      )}
      <span className={look.meta}>
        <span>{formatSize(file.size)}</span>
        <Author file={file} you={you} />
      </span>
      {file.conflict && <span className={look.flag}>! kept both</span>}
      {file.note && <span className={`${look.flag} ${styles.path}`}>{visiblePath(file.note)}</span>}
      {file.executable && <span className={look.flag}>script: opens only in its folder</span>}
      <div className={look.flag}>
        <ActionLine action={action} />
      </div>
    </li>
  );
}
