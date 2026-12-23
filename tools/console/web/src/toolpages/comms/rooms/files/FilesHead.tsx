// Above the list: when it last synced, where the folder is and why syncing may be stopped.
import { showRoomFile } from "../../../../api/rooms";
import type { FilesPart, RoomHead } from "../../../../api/rooms";
import { ActionLine, look, useRoomAction } from "../../../../rooms";
import { formatWhen } from "../../../../time";
import { Button, Mark, visiblePath } from "../../../../ui";
import { READY } from "../settings/form";
import { isOut, syncStop } from "./fileWords";
import styles from "./files.module.css";

/**
 * `Show folder` shows a file that is here, one at the top level if any: the daemon takes only a
 * file's path.
 */
function ShowFolder({ room, files }: { room: RoomHead; files: FilesPart }) {
  const action = useRoomAction();
  const synced = files.rows.filter((row) => row.state === "synced");
  const here = synced.find((row) => !row.path.includes("/")) ?? synced[0];
  const none = files.unchecked.includes("rows") ? "couldn't read the files" : "no files here yet";
  const why = isOut(room) ? "You're no longer in this room" : here ? null : none;
  return (
    <>
      <Button
        offReason={why ?? undefined}
        pending={action.isPending}
        onClick={() =>
          here && void action.run(() => showRoomFile(room.id, here.path), { lead: "Not shown" })
        }
      >
        Show folder
      </Button>
      <ActionLine action={action} />
    </>
  );
}

export function FilesHead(props: { room: RoomHead; files: FilesPart; now: number }) {
  const { room, files, now } = props;
  const stop = syncStop(room);
  const when = files.lastSynced === null ? "" : formatWhen(files.lastSynced, now);
  // With rows unread, "never synced" isn't known.
  const synced = when
    ? `Last synced ${when}`
    : files.unchecked.includes("rows")
      ? ""
      : "Not synced yet";
  return (
    <>
      <p className={look.line}>
        {synced}
        {files.folder !== null ? (
          <bdi dir="ltr" className={styles.path}>
            {visiblePath(files.folder)}
          </bdi>
        ) : (
          files.unchecked.includes("folder") && (
            <span>Couldn&apos;t check this room&apos;s folder.</span>
          )
        )}
        {READY.fileOpen && <ShowFolder room={room} files={files} />}
      </p>
      {stop && (
        <p className={look.line} role="status">
          {stop.shape && <Mark shape={stop.shape} />} {stop.words}
        </p>
      )}
    </>
  );
}
