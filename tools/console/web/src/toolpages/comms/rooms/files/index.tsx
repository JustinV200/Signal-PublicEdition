// The Files tab (U43 part B): waiting shares, held deletes, the head and the room's list.
import type { FilesPart, RoomHead } from "../../../../api/rooms";
import { keyedName, look, PartGate, refreshRoom, useRoomPart } from "../../../../rooms";
import { Button, Mark, visiblePath } from "../../../../ui";
import { WaitingShares } from "../shares";
import type { RoomTab, RoomTabProps } from "../room/types";
import { FileList } from "./FileList";
import { FilesHead } from "./FilesHead";
import { tabWords } from "./fileWords";
import { HeldDeletes } from "./HeldDeletes";
import { pollDelay, useFilePoll } from "./useFilePoll";

/** The list, or why it is short. Only a whole, fresh, empty read says there are no files. */
export function FilesList(props: {
  room: RoomHead;
  files: FilesPart;
  isStale: boolean;
  now: number;
}) {
  const { room, files, isStale, now } = props;
  const isShort = files.unchecked.includes("rows");
  const folder = files.folder === null ? "this room's folder" : visiblePath(files.folder);
  return (
    <>
      {isShort && (
        <p className={look.line} role="status">
          ? Couldn&apos;t read every file.
          <Button onClick={() => refreshRoom(room.id)}>Check again</Button>
        </p>
      )}
      {files.rows.length === 0 && !isShort && !isStale && (
        <>
          <p className={look.lead}>NO FILES YET</p>
          <p className={look.hint}>
            {room.kind === "dm" && files.folder === null ? (
              "The folder is being made."
            ) : (
              <>
                Put files in <bdi dir="ltr">{folder}</bdi> and they sync to{" "}
                {room.dm ? <bdi>{keyedName(room.dm.person)}</bdi> : "every member"}.
              </>
            )}
          </p>
        </>
      )}
      <FileList room={room} rows={files.rows} now={now} />
    </>
  );
}

function FilesPanel(props: RoomTabProps) {
  const { room, now, blockedWhy } = props;
  const files = useRoomPart(room.id, "files");
  useFilePoll(room.id, pollDelay(files.data?.rows ?? []), files);
  return (
    <>
      {/* A direct message has no shares to approve. */}
      {room.kind !== "dm" && <WaitingShares {...props} />}
      <HeldDeletes room={room} files={files} blockedWhy={blockedWhy} />
      <PartGate part={files} what="the files" onRetry={() => refreshRoom(room.id)}>
        {(data) => (
          <>
            <FilesHead room={room} files={data} now={now} />
            <FilesList room={room} files={data} isStale={files.error !== null} now={now} />
          </>
        )}
      </PartGate>
    </>
  );
}

function FilesWords({ room }: RoomTabProps) {
  const files = useRoomPart(room.id, "files");
  const said = tabWords(files.data, files.error !== null);
  if (!said) return null;
  if (said.words === "?") {
    return (
      <>
        <span aria-hidden="true">?</span>
        <span className="sr-only">couldn&apos;t check the files</span>
      </>
    );
  }
  return (
    <>
      {said.shape && <Mark shape={said.shape} />} {said.words}
    </>
  );
}

const Files: RoomTab = { id: "files", label: "Files", Panel: FilesPanel, Words: FilesWords };

export default Files;
