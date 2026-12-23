// The summary you opt in to: shown whole, and dropped and read again when anything behind it
// changes. What is sent is the hash of the summary on screen and your own trust tick.
import { useEffect, useRef, useState } from "react";
import { optIn } from "../../../../api/rooms";
import { look, refreshRoom, useRoomAction, useRoomPart } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import { knownOf } from "../settings/form";
import { emailDraftFrom } from "../shared";
import { SummaryView, useSummary } from "../join/summary";
import { CHANGED, ON_DESKTOP, STEP_DOWN } from "./optInWords";
import { SharingLine } from "./SharingLine";

export interface ReviewProps {
  room: string;
  /** Call at the click; what it returns opens the room if you're still here. */
  noteDone(): () => void;
  onCancel(): void;
  refreshList(): void;
}

export function Review({ room, noteDone, onCancel, refreshList }: ReviewProps) {
  const settings = useRoomPart(room, "settings");
  const sharing = knownOf(settings, "fileSharing");
  // The email field isn't shown when opting in.
  const [email] = useState(() => emailDraftFrom(null));
  const summary = useSummary(room, "opt_in", email);
  const action = useRoomAction();
  const { state, error, drop } = summary;

  // The line above the summary changed: what you read is no longer what you'd agree to.
  const said = sharing.kind === "known" ? sharing.value : sharing.kind;
  const seen = useRef<string | null>(null);
  useEffect(() => {
    // A read that failed is no change: dropping then would clear your trust tick.
    if (said === "reading" || said === "failed") return;
    if (seen.current !== null && seen.current !== said) drop();
    seen.current = said;
  }, [said, drop]);

  const confirm = async () => {
    const hash = state.shown?.summary.hash;
    if (!hash) return;
    const done = noteDone();
    let isChanged = false;
    const reply = await action.run(
      async () => {
        const result = await optIn(room, hash, state.form.isTrusted);
        isChanged = result.kind === "refused" && result.code === "changed_meanwhile";
        return result;
      },
      { lead: "Couldn't opt in" },
    );
    refreshRoom(room);
    refreshList();
    if (reply) return done();
    if (isChanged) {
      drop();
      action.clear();
    }
  };

  if (!state.shown || sharing.kind === "reading") {
    return (
      <div className={look.form}>
        {error ? (
          <p className={look.line} role="alert">
            <span className={look.error}>
              <Mark shape="cross" /> Couldn&apos;t read the room: {error.error}
            </span>
            <Button onClick={summary.reload}>Try again</Button>
          </p>
        ) : (
          <p className={look.line} role="status">
            <Mark shape="half" /> Reading the room…
          </p>
        )}
        <div className={look.buttons}>
          <Button onClick={onCancel}>Cancel</Button>
        </div>
      </div>
    );
  }
  const isFullTrust = state.shown.summary.mode === "full_trust";
  return (
    <div className={look.form}>
      <p className={look.line}>{STEP_DOWN}</p>
      <p className={look.line}>{ON_DESKTOP}</p>
      {isFullTrust && <SharingLine room={room} known={sharing} />}
      <SummaryView
        purpose="opt_in"
        state={state}
        onForm={summary.onForm}
        notice={
          state.isChanged && (
            <>
              <Mark shape="half" /> {CHANGED}
            </>
          )
        }
        action={action}
        onConfirm={() => void confirm()}
        onCancel={onCancel}
      />
    </div>
  );
}
