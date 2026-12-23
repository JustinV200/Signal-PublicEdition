// What a signing write changed besides what was asked (Amendments 32 and 35). The panel holds
// these: a kick removes its row, and a promote or demote moves it, so a row couldn't.
import { useState } from "react";
import { look } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";

export interface AlsoReport {
  /** The change it came with: "Kick 7F3A Sam". */
  what: string;
  /** The daemon's lines; null when they couldn't be checked. */
  also: string[] | null;
}

export type ReportAlso = (report: AlsoReport) => void;

type Note = AlsoReport & { id: number; room: string };

/** The room's notes, each kept until dismissed. An empty list means nothing else changed. */
export function useAlsoNotes(room: string) {
  const [notes, setNotes] = useState<Note[]>([]);
  const report: ReportAlso = (next) => {
    if (next.also?.length === 0) return;
    setNotes((all) => [...all, { ...next, room, id: (all.at(-1)?.id ?? 0) + 1 }]);
  };
  const dismiss = (id: number) => setNotes((all) => all.filter((note) => note.id !== id));
  return { notes: notes.filter((note) => note.room === room), report, dismiss };
}

export function AlsoNotes({ notes, dismiss }: { notes: Note[]; dismiss(id: number): void }) {
  return notes.map(({ id, what, also }) => (
    <div key={id} role="status">
      <p className={look.line}>
        <Mark shape="half" /> {what}:{" "}
        {also
          ? "This also changed:"
          : "This may have changed something else too. Check the room's history."}
      </p>
      {also && (
        <ul className={look.plainList}>
          {also.map((line, index) => (
            <li key={index}>{line}</li>
          ))}
        </ul>
      )}
      <Button onClick={() => dismiss(id)}>Dismiss</Button>
    </div>
  ));
}
