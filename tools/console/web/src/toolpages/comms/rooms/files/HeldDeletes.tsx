// Files that left your folder and whose delete waits for you: ask members for them back, or
// delete them for everyone. The paths are members' words. It stays mounted with no card, so the
// result of the answer that cleared the list still shows.
import { useState } from "react";
import { restoreDeletes, sendDeletes } from "../../../../api/rooms";
import type { FilesPart, RoomHead } from "../../../../api/rooms";
import { ActionLine, look, refreshRoom, useRoomAction } from "../../../../rooms";
import type { PartView } from "../../../../rooms";
import { Button, Mark, visiblePath } from "../../../../ui";
import { isOut } from "./fileWords";
import styles from "./files.module.css";
import { useListChange } from "./useListChange";

interface HeldDeletesProps {
  room: RoomHead;
  files: PartView<FilesPart>;
  blockedWhy: string | null;
}

const filesWord = (count: number): string => `${count} ${count === 1 ? "file" : "files"}`;

/** What a delete did, when some may still wait (Amendment 50). */
export function sentWords(count: number, sent: number, held: number | null): string {
  if (held === null) return `${sent} of ${count} deleted. Couldn't check how many still wait.`;
  if (held === 0 && sent >= count) return `Deleted ${filesWord(sent)} for everyone`;
  return `${sent} of ${count} deleted. ${held} still wait for your OK.`;
}

/** Asking only starts it: a file comes back when a member who holds it sends it. */
export const askedWords = (restored: number): string =>
  restored === 0
    ? "There was nothing to ask for."
    : `Asked other members for ${filesWord(restored)}. ` +
      "Each one comes back only when a member who has it is online.";

export function HeldDeletes({ room, files, blockedWhy }: HeldDeletesProps) {
  const ask = useRoomAction();
  const send = useRoomAction();
  const [result, setResult] = useState("");
  const data = files.data;
  const isUnchecked = data?.unchecked.includes("heldDeletes") ?? false;
  const held = isUnchecked ? null : (data?.heldDeletes ?? null);
  const list = useListChange(held && JSON.stringify([held.count, held.sample]));

  const settle = () => refreshRoom(room.id);
  const askBack = async () => {
    setResult("");
    send.clear();
    const done = await ask.run(() => restoreDeletes(room.id), { lead: "Not asked for" });
    if (done) setResult(askedWords(done.restored));
    settle();
  };
  const deleteAll = async (count: number) => {
    setResult("");
    ask.clear();
    const done = await send.run(() => sendDeletes(room.id, count), { lead: "Not deleted" });
    if (done) setResult(sentWords(count, done.sent, done.held));
    settle();
  };

  // First match wins; both buttons answer for the list on screen, so an old one gets neither.
  const offBoth = isOut(room)
    ? "you're no longer in this room"
    : files.error
      ? "couldn't check this just now"
      : list.isSettling
        ? "one moment"
        : null;
  const offDelete = offBoth ?? blockedWhy;

  return (
    <>
      {isUnchecked && (
        <p className={look.line} role="status">
          ? Couldn&apos;t check for deletes on hold.
          <Button onClick={settle}>Check again</Button>
        </p>
      )}
      {held && (
        <div role="group" aria-label="Deletes waiting for you" className={look.warnPanel}>
          <p className={look.lead}>
            ! {filesWord(held.count)} disappeared from your folder. Nobody else&apos;s copies have
            changed.
          </p>
          <ul className={look.plainList}>
            {held.sample.map((path) => (
              <li key={path} className={styles.path}>
                <bdi dir="ltr">{visiblePath(path)}</bdi>
              </li>
            ))}
            {held.count > held.sample.length && <li>and {held.count - held.sample.length} more</li>}
          </ul>
          {list.isChanged && (
            <p className={look.line} role="status">
              The list changed; look again.
            </p>
          )}
          {files.error && <p className={look.line}>Checking…</p>}
          <div className={styles.answers}>
            <Button
              primary
              offReason={offBoth ?? undefined}
              pending={ask.isPending}
              onClick={() => !send.isPending && void askBack()}
            >
              Ask for them back
            </Button>
            <Button
              offReason={offDelete ?? undefined}
              pending={send.isPending}
              onClick={() => !ask.isPending && void deleteAll(held.count)}
            >
              Delete for everyone…
            </Button>
          </div>
          {offDelete && <p className={look.reason}>{offDelete}</p>}
        </div>
      )}
      <ActionLine action={ask} />
      <ActionLine action={send} usesDialog />
      {result && (
        <p className={look.line} role="status">
          <Mark shape="check" /> {result}
        </p>
      )}
    </>
  );
}
