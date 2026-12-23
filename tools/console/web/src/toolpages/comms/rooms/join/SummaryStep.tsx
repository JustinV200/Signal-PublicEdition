// The summary while joining: reads it, shows it, and signs the request on the Join click.
import type { ReactNode } from "react";
import { confirmJoin } from "../../../../api/rooms";
import type { JoinState, Person } from "../../../../api/rooms";
import { keyedName, listNames, look, useRoomAction } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import { emailDraftFrom, useRoomsSettings } from "../shared";
import type { EmailDraft } from "../shared";
import { clearEmail, keepEmail, keptEmail } from "./drafts";
import { confirmBody, SummaryView, useSummary } from "./summary";
import type { SummaryForm } from "./summary";

export interface SummaryStepProps {
  join: JoinState;
  onCancel(): void;
  /** `Cancel`, `Leave` on a re-confirm, `Back` after a cancel. */
  cancelLabel: string;
  onConfirmed(join: JoinState, reportWords: string): void;
  reload(): void;
}

const LABEL_WORDS: Partial<Record<NonNullable<Person["label"]>, string>> = {
  new: " (new to you)",
  different_key: " (different key)",
};

/** Why the screen came back, names first. */
export function noticeOf(join: JoinState, isChanged: boolean): ReactNode {
  const isAgain = join.stage === "confirm_again";
  const names = isAgain
    ? join.newMembers.map(
        (person) => keyedName(person) + (LABEL_WORDS[person.label ?? "you"] ?? ""),
      )
    : [];
  const isRoomChanged = isChanged || (isAgain && names.length === 0);
  if (names.length === 0 && !isRoomChanged) return null;
  return (
    <>
      {names.length > 0 && (
        <span>
          <Mark shape="half" /> New members since you checked: {listNames(names)}. Nothing was sent.
          Check again before joining.{" "}
        </span>
      )}
      {isRoomChanged && (
        <span>
          <Mark shape="half" /> The room changed since you checked. Check again before joining.
        </span>
      )}
    </>
  );
}

function SummaryBody(props: SummaryStepProps & { email: EmailDraft }) {
  const { join, reload } = props;
  const summary = useSummary(join.room, "join", props.email);
  const action = useRoomAction();
  const { state, error } = summary;

  const onForm = (form: SummaryForm) => {
    keepEmail(join.room, form.email);
    summary.onForm(form);
  };
  // The click is the only thing that signs.
  const confirm = async () => {
    const body = confirmBody(state, performance.now());
    if (!body) return;
    let isChanged = false;
    let wasSent = false;
    const reply = await action.run(
      async () => {
        wasSent = true;
        const result = await confirmJoin(join.room, body);
        isChanged = result.kind === "refused" && result.code === "changed_meanwhile";
        return result;
      },
      { lead: "Couldn't join" },
    );
    if (!wasSent) return;
    if (reply) {
      clearEmail(join.room);
      props.onConfirmed(reply.join, reply.reportWords);
      return;
    }
    // The notice above the fresh summary says the room changed; the failed line would repeat it.
    if (isChanged) {
      summary.drop();
      action.clear();
    }
    // Also the request may be signed, or the stage may have moved on.
    reload();
  };

  if (!state.shown) {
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
          <Button onClick={props.onCancel}>{props.cancelLabel}</Button>
        </div>
      </div>
    );
  }
  return (
    <SummaryView
      purpose="join"
      state={state}
      onForm={onForm}
      notice={noticeOf(join, state.isChanged)}
      action={action}
      onConfirm={() => void confirm()}
      onCancel={props.onCancel}
      cancelLabel={props.cancelLabel}
    />
  );
}

/** Waits for the remembered email, so the form is right from the start. */
export function SummaryStep(props: SummaryStepProps): ReactNode {
  const settings = useRoomsSettings();
  if (!settings.data && !settings.error) {
    return (
      <div className={look.form}>
        <p className={look.line} role="status">
          <Mark shape="half" /> Reading the room…
        </p>
        <div className={look.buttons}>
          <Button onClick={props.onCancel}>{props.cancelLabel}</Button>
        </div>
      </div>
    );
  }
  const email = keptEmail(props.join.room) ?? emailDraftFrom(settings.data);
  return <SummaryBody {...props} email={email} />;
}
