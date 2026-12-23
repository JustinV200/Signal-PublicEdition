// The Code tab: warnings, the files waiting for your yes (answered on Files), the linked repos,
// work in progress and what agents shared. Linking sits outside the part's gate, so what was
// typed stays through a failed read.
import { look, PartGate, refreshRoom, useRoomPart, WarningLine } from "../../../../rooms";
import type { CodePart, RoomHead } from "../../../../api/rooms";
import { Button } from "../../../../ui";
import { openTab } from "../nav";
import type { RoomTab, RoomTabProps } from "../room/types";
import { LinkRepo } from "./LinkRepo";
import { RepoRow } from "./RepoRow";
import { Work } from "./Work";

/** Only a Full trust room has a Files tab to go to, and files to share. */
function FilesLine({ room, words }: { room: RoomHead; words: string }) {
  return (
    <p className={look.line} role="status">
      {words}
      <Button onClick={() => openTab(room.id, "files")}>Go to Files</Button>
    </p>
  );
}

function Waiting({ room }: { room: RoomHead }) {
  const count = room.sharesWaiting;
  if (room.mode !== "full_trust" || count === 0) return null;
  const words =
    count === null
      ? "? Couldn't check for files waiting to be shared."
      : `${count} ${count === 1 ? "file waits" : "files wait"} for your yes.`;
  return <FilesLine room={room} words={words} />;
}

function Warnings({ code }: { code: CodePart }) {
  if (code.unchecked.includes("warnings")) {
    return <p className={look.line}>? Couldn&apos;t check for overlaps and conflicts.</p>;
  }
  if (code.warnings.length === 0) return null;
  return (
    <>
      {code.warnings.map((warning, at) => (
        <WarningLine
          key={at}
          warning={warning}
          repoName={code.repos.find((repo) => repo.id === warning.repo)?.name ?? null}
        />
      ))}
      <p className={look.hint}>Nothing on disk changed.</p>
    </>
  );
}

function SharedByAgents({ room, code }: { room: RoomHead; code: CodePart }) {
  const count = code.sharedFiles.length;
  if (room.mode !== "full_trust" && count === 0) return null;
  const words = code.unchecked.includes("sharedFiles")
    ? "? Couldn't check what agents shared."
    : `${count} ${count === 1 ? "file" : "files"} shared by agents.`;
  return (
    <>
      <p className={look.lead}>SHARED BY AGENTS</p>
      <FilesLine room={room} words={words} />
    </>
  );
}

function CodePanel(props: RoomTabProps) {
  const { room, now, blockedWhy } = props;
  const code = useRoomPart(room.id, "code");
  const none =
    room.mode === "secure"
      ? "No repos linked. Link a clone and members' agents can ask about it."
      : "No repos linked. Link a clone and members who link the same remote see each other's work.";
  return (
    <>
      {code.data && <Warnings code={code.data} />}
      <Waiting room={room} />
      <p className={look.lead}>LINKED REPOS</p>
      <PartGate part={code} what="the repos" onRetry={() => refreshRoom(room.id)}>
        {(data) =>
          data.repos.length === 0 ? (
            <p className={look.hint}>{none}</p>
          ) : (
            <ul className={look.rows}>
              {data.repos.map((repo) => (
                <RepoRow key={repo.id} room={room.id} repo={repo} blockedWhy={blockedWhy} />
              ))}
            </ul>
          )
        }
      </PartGate>
      <LinkRepo room={room} blockedWhy={blockedWhy} />
      {code.data && (
        <>
          <Work room={room} code={code.data} now={now} />
          <SharedByAgents room={room} code={code.data} />
        </>
      )}
      <p className={look.line}>
        Whether agents may share files is in Settings.
        <Button onClick={() => openTab(room.id, "settings")}>Go to Settings</Button>
      </p>
    </>
  );
}

function CodeTabWords({ room }: RoomTabProps) {
  const { data } = useRoomPart(room.id, "code");
  const count = (data?.warnings ?? []).length;
  return count > 0 ? `! ${count}` : null;
}

const Code: RoomTab = { id: "code", label: "Code", Panel: CodePanel, Words: CodeTabWords };

export default Code;
