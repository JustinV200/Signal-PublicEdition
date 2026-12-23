// The signed role and grant entries (spec 8), read only while open. The daemon's words name
// people, so the author's key stands before them.
import { useState } from "react";
import type { HistoryPart } from "../../../../../api/rooms";
import { look, PartGate, plainName, refreshRoom, useRoomPart } from "../../../../../rooms";
import { formatWhen } from "../../../../../time";
import { Button } from "../../../../../ui";

function leftOutWords(leftOut: number | null): string {
  if (leftOut === null) return "Newest 100 entries";
  return leftOut > 0 ? `Newest 100 entries, ${leftOut} more not shown` : "";
}

export function HistoryRows({ data, now }: { data: HistoryPart; now: number }) {
  const more = leftOutWords(data.leftOut);
  return (
    <>
      {data.rows.length === 0 && <p className={look.hint}>No role or grant changes yet.</p>}
      <ul className={look.plainList}>
        {data.rows.map((row) => (
          <li key={row.id}>
            {formatWhen(row.at, now)} <code title={row.by.keyFull}>{row.by.keyShort}</code>{" "}
            {plainName(row.words, Infinity)}
            {row.dropped && ` · didn't count: ${plainName(row.dropped, Infinity)}`}
          </li>
        ))}
      </ul>
      {more && <p className={look.hint}>{more}</p>}
    </>
  );
}

export function HistorySection({ room, now }: { room: string; now: number }) {
  const [isOpen, setIsOpen] = useState(false);
  const part = useRoomPart(room, isOpen ? "history" : null);
  return (
    <section className={look.section}>
      <div>
        <Button expanded={isOpen} onClick={() => setIsOpen(!isOpen)}>
          History
        </Button>
      </div>
      {isOpen && (
        <PartGate part={part} what="history" onRetry={() => refreshRoom(room, ["history"])}>
          {(data) => <HistoryRows data={data} now={now} />}
        </PartGate>
      )}
    </section>
  );
}
