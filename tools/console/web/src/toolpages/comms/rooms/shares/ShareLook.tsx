// The waiting file itself, and the one button that shares it. Share waits until the text has
// been on screen a moment, or, for a file that can't be shown, until a copy is saved.
import { useEffect, useMemo, useState } from "react";
import { UnauthorizedError } from "../../../../api/client";
import { allowShare, getShareFile } from "../../../../api/rooms";
import type { RoomsResult, ShareReview } from "../../../../api/rooms";
import { ActionLine, look, refreshRoom, useRoomAction, WarnText } from "../../../../rooms";
import type { RoomAction } from "../../../../rooms";
import { Button, visiblePath, visibleText } from "../../../../ui";
import { SETTLE_MS } from "../files/useListChange";
import { WAITING_WHY } from "./named";
import styles from "./shares.module.css";

/** True whether the file, the members or what the console remembers showing changed. */
const CHANGED = "Something changed since you looked. Look again.";
/** Long enough for the browser to have taken the bytes. */
const REVOKE_MS = 60_000;

/** Hands the file to the browser's downloads; throws unless the whole body came. */
async function saveCopy(room: string, share: ShareReview): Promise<RoomsResult<object>> {
  try {
    const url = URL.createObjectURL(await getShareFile(room, share.id));
    const link = document.createElement("a");
    link.href = url;
    link.download = visiblePath(share.name);
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), REVOKE_MS);
    return { kind: "done" };
  } catch (error) {
    if (error instanceof UnauthorizedError) throw error;
    const words = error instanceof Error ? error.message : String(error);
    // A download changes nothing, so a failure is just that, never "may have gone through".
    return { kind: "refused", code: "refused", words, fix: "", command: "", body: {} };
  }
}

export interface ShareLookProps {
  room: string;
  review: ShareReview;
  blockedWhy: string | null;
  give: RoomAction;
  /** The `give` press that is out, or just ended, was this file's. */
  isGiving: boolean;
  onGive(): void;
  /** The file isn't the one shown any more. */
  onDrop(): void;
}

export function ShareLook(props: ShareLookProps) {
  const { room, review, blockedWhy, give, isGiving, onGive, onDrop } = props;
  const save = useRoomAction();
  const [isSeen, setIsSeen] = useState(false);
  const shown = useMemo(
    () => (review.text === null ? null : visibleText(review.text)),
    [review.text],
  );

  useEffect(() => {
    if (shown === null) return;
    const timer = setTimeout(() => setIsSeen(true), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [shown]);

  const saveIt = async () => {
    const done = await save.run(() => saveCopy(room, review), {
      lead: "Couldn't save it",
      done: "Saved a copy to your downloads.",
    });
    if (done) setIsSeen(true);
  };
  const share = async () => {
    onGive();
    const call = async () => {
      const result = await allowShare(room, review.id, review.sha256);
      const isStale =
        result.kind === "refused" &&
        (result.code === "not_shown" || result.code === "changed_meanwhile");
      if (!isStale) return result;
      onDrop();
      return { ...result, words: CHANGED };
    };
    const done = await give.run(call, { lead: "", done: "Shared. It's in this room's folder." });
    if (done) onDrop();
    refreshRoom(room);
  };

  const isOtherOut = give.isPending && !isGiving;
  const why =
    blockedWhy ?? (isOtherOut ? WAITING_WHY : null) ?? (isSeen ? null : "Look at it first");
  return (
    <div className={look.field}>
      {shown === null ? (
        <p className={look.hint}>
          This can&apos;t be shown here (not plain text, or over 512 KB). Save it and look at it
          first.
        </p>
      ) : (
        <>
          {shown.hidden > 0 && (
            <WarnText>Hidden characters are spelled out as &lt;U+XXXX&gt;.</WarnText>
          )}
          <pre className={styles.file} tabIndex={0} aria-label="the file's text">
            {shown.shown}
          </pre>
        </>
      )}
      <div className={look.buttons}>
        <Button pending={save.isPending} onClick={saveIt}>
          Save a copy
        </Button>
        <Button offReason={why ?? undefined} pending={give.isPending && isGiving} onClick={share}>
          Share with the room…
        </Button>
        {why && <span className={look.reason}>{why}</span>}
      </div>
      <ActionLine action={save} />
    </div>
  );
}
