// Your join report: what members always get, and the three parts you choose.
import { useState } from "react";
import { saveReport } from "../../../../../api/rooms";
import type { ReportTick } from "../../../../../api/rooms";
import { ActionLine, look, refreshRoom, useRoomAction, WarnText } from "../../../../../rooms";
import { knownOf, mayBeOn, NotKnown, TakeBack } from "../form";
import type { SectionProps } from "../parts";
import { dropTicks, ReportRow } from "./ReportRow";
import { AUTOMATIC, CLOSED_BOX, UNTICKED } from "./reportWords";

const PARTS: ReportTick[] = ["files", "information", "scripts"];
export const WHO_GETS = "Members of this room also get each part you tick and save:";

export function JoinReport({ room, settings, blockedWhy }: SectionProps) {
  const known = knownOf(settings, "optIn");
  const reread = () => refreshRoom(room.id);
  const saved = known.kind === "known" ? known.value : null;
  // Here, not in the rows: a failed read unmounts those, and what you typed must stay.
  const [box, setBox] = useState(CLOSED_BOX);
  const actions = {
    files: useRoomAction(),
    information: useRoomAction(),
    scripts: useRoomAction(),
  };
  const shareNothing = async () => {
    const result = await saveReport(room.id, { nothing: true });
    if (result.kind === "done") dropTicks(room.id);
    return result;
  };
  return (
    <div className={look.field}>
      <p className={look.hint}>{AUTOMATIC}</p>
      <NotKnown known={known} what="your join report" onRetry={reread} />
      {saved?.tooBig && (
        <p className={look.line} role="status">
          <WarnText>Too big: not being shared</WarnText>
        </p>
      )}
      {saved?.collecting && (
        <p className={look.line} role="status">
          Collecting your report…
        </p>
      )}
      {saved && <p className={look.line}>{WHO_GETS}</p>}
      {PARTS.map((part) =>
        saved ? (
          <ReportRow
            key={part}
            room={room.id}
            part={part}
            saved={saved}
            blockedWhy={blockedWhy}
            box={box}
            setBox={setBox}
            action={actions[part]}
          />
        ) : (
          // Why a save failed stays readable while the report can't be read.
          <ActionLine key={part} action={actions[part]} />
        ),
      )}
      <TakeBack
        label="Share nothing"
        done={UNTICKED}
        isOffered={mayBeOn(known, (value) => value.ticked.length === 0)}
        run={shareNothing}
        onSettled={reread}
      />
    </div>
  );
}
