// The New room pane (spec 5): name, mode and the email line, then the recovery code step.
import { useId } from "react";
import type { ReactNode } from "react";
import { createRoom } from "../../../../api/rooms";
import { ActionLine, look, useRoomAction } from "../../../../rooms";
import { Button } from "../../../../ui";
import { closePlace, openPlace, useStillHere } from "../nav";
import type { PlaceProps } from "../nav";
import { holdRecoveryCode } from "../recovery";
import {
  EmailConsent,
  emailBlock,
  emailDraftFrom,
  inputClass,
  ModeChoices,
  useRoomsSettings,
} from "../shared";
import styles from "./create.module.css";
import { clearCreateDraft, clearSentDraft, useCreateDraft } from "./draft";
import { folderName } from "./folderName";
import { isPlainEnter } from "./isPlainEnter";

const NAME_MAX = 64;
const NOT_READY = "name the room and tick the email line first";

function useCreate(refreshList: () => void) {
  const [draft, change] = useCreateDraft();
  const settings = useRoomsSettings();
  const action = useRoomAction();
  const mark = useStillHere();
  const email = draft.email ?? emailDraftFrom(settings.data);
  const name = draft.name.trim();
  const isReady = name !== "" && emailBlock(email) === null;

  const submit = async () => {
    if (!isReady || action.isPending) return;
    const stillHere = mark();
    const body = { name, mode: draft.mode, email: email.address, emailConsent: true as const };
    const made = await action.run(
      async () => {
        const reply = await createRoom(body);
        // Held here so it happens even if the pane has closed: the code can't be lost.
        if (reply.kind === "done") {
          const { room, recoveryCode: code, recoveryKey: key } = reply;
          holdRecoveryCode({ room, name, code, key });
          clearSentDraft(draft);
        }
        return reply;
      },
      { lead: "Couldn't make the room" },
    );
    refreshList();
    if (made && stillHere()) openPlace({ kind: "recovery", room: made.room, name });
  };
  return { draft, change, email, isReady, submit, action };
}

/** A reply that never came: the room may exist, so say so before another is made. */
export function MaybeMade({ onAgain, onCancel }: { onAgain(): void; onCancel(): void }) {
  return (
    <>
      <p className={look.line} role="alert">
        <span className={look.warn}>
          ! The room may have been made. Look for it in the list first.
        </span>
        <span>
          If it&apos;s there and doesn&apos;t offer you a recovery code, end it and make a new one.
        </span>
      </p>
      <div className={look.buttons}>
        <Button onClick={onAgain}>Make another</Button>
        <Button onClick={onCancel}>Cancel</Button>
      </div>
    </>
  );
}

export default function CreatePane({ refreshList }: PlaceProps<"create">): ReactNode {
  const { draft, change, email, isReady, submit, action } = useCreate(refreshList);
  const id = useId();
  const cancel = () => {
    clearCreateDraft();
    closePlace();
  };
  return (
    <div className={look.form}>
      <h3 tabIndex={-1}>New room</h3>
      <fieldset className={`${look.form} ${styles.fields}`} disabled={action.isPending}>
        <div className={look.field}>
          <label htmlFor={id}>Room name</label>
          <input
            id={id}
            type="text"
            className={inputClass}
            maxLength={NAME_MAX}
            autoFocus
            value={draft.name}
            onChange={(event) => change({ name: event.target.value })}
            onKeyDown={(event) => {
              if (isPlainEnter(event)) void submit();
            }}
          />
          <span className={look.hint}>
            Its folder: ~/Signal Rooms/{draft.name ? folderName(draft.name) : "<name>"}
          </span>
        </div>
        <ModeChoices value={draft.mode} onChange={(mode) => change({ mode })} />
        <p className={look.hint}>You can change it later; raising it asks each member to opt in.</p>
        <EmailConsent draft={email} onChange={(next) => change({ email: next })} />
      </fieldset>
      {action.outcome?.isUncertain ? (
        <MaybeMade onAgain={action.clear} onCancel={cancel} />
      ) : (
        <>
          <div className={look.buttons}>
            <Button
              primary
              awaitsInput={!isReady}
              quietReason={isReady ? undefined : NOT_READY}
              pending={action.isPending}
              onClick={() => void submit()}
            >
              Create room
            </Button>
            <Button onClick={cancel}>Cancel</Button>
          </div>
          {!isReady && <p className={look.reason}>{NOT_READY}</p>}
          <ActionLine action={action} />
        </>
      )}
    </div>
  );
}
