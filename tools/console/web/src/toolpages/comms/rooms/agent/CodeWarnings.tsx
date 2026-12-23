// The code overlaps and conflicts at the end of the agent thread: the state now, not history.
// Read only in the modes that share code.
import { look, useRoomPart, WarningLine } from "../../../../rooms";
import type { RoomHead } from "../../../../api/rooms";
import { Button } from "../../../../ui";
import { openTab } from "../nav";

const SHOWN_MAX = 3;

export function CodeWarnings({ room }: { room: RoomHead }) {
  const sharesCode = room.mode === "full_trust" || room.mode === "secure";
  const { data, error } = useRoomPart(room.id, sharesCode ? "code" : null);
  const warnings = data?.warnings ?? [];
  const isUnchecked =
    (error !== null && error.code !== "not_built") || data?.unchecked.includes("warnings");
  const rest = warnings.length - SHOWN_MAX;
  return (
    <>
      {warnings.slice(0, SHOWN_MAX).map((warning, at) => (
        <WarningLine
          key={at}
          warning={warning}
          repoName={data?.repos.find((repo) => repo.id === warning.repo)?.name ?? null}
        />
      ))}
      {rest > 0 && (
        <Button onClick={() => openTab(room.id, "code")}>{`${rest} more in Code`}</Button>
      )}
      {isUnchecked && (
        <p className={look.line}>? Couldn&apos;t check for overlaps and conflicts.</p>
      )}
    </>
  );
}
