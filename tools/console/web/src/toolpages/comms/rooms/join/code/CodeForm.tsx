// One attempt at a code. Cancel throws this form away, so its late reply moves nobody.
import { useId, useLayoutEffect, useRef } from "react";
import type { ChangeEvent } from "react";
import { joinRoom } from "../../../../../api/rooms";
import { ActionLine, look, useRoomAction } from "../../../../../rooms";
import { Button, Mark } from "../../../../../ui";
import { isPlainEnter } from "../../create";
import { closePlace, openPlace, useStillHere } from "../../nav";
import { inputClass } from "../../shared";
import { CODE_LENGTH, caretAfter, codeDraft } from "./codeDraft";
import { clearCode, keepCode, useKeptCode } from "../drafts";

const NOT_READY = "type the whole code first";

/** The kept code, redrawn in the code's shape with the caret where it was typed. */
function useCodeField() {
  const text = useKeptCode();
  const ref = useRef<HTMLInputElement>(null);
  const caret = useRef<number | null>(null);
  useLayoutEffect(() => {
    if (caret.current !== null) ref.current?.setSelectionRange(caret.current, caret.current);
    caret.current = null;
  });
  const onChange = (event: ChangeEvent<HTMLInputElement>) => {
    const raw = event.target.value;
    caret.current = caretAfter(raw, event.target.selectionStart ?? raw.length);
    keepCode(codeDraft(raw));
  };
  return { text, ref, onChange };
}

export function CodeForm(props: { onCancelCheck(): void; refreshList(): void }) {
  const { text, ref, onChange } = useCodeField();
  const action = useRoomAction();
  const mark = useStillHere();
  const id = useId();
  const isReady = text.length === CODE_LENGTH;

  const check = async () => {
    if (!isReady || action.isPending) return;
    const stillHere = mark();
    const reply = await action.run(() => joinRoom(text), { lead: "" });
    // Also after a failure: a reply that never came may still have started a join.
    props.refreshList();
    if (!reply || !stillHere()) return;
    clearCode();
    openPlace({ kind: "joining", room: reply.join.room, name: reply.join.name });
  };
  const cancel = () => {
    clearCode();
    closePlace();
  };

  return (
    <div className={look.form}>
      <div className={look.field}>
        <label htmlFor={id}>Join code</label>
        <input
          id={id}
          ref={ref}
          type="text"
          className={inputClass}
          autoFocus
          autoComplete="off"
          spellCheck={false}
          placeholder="R4T9P-K7Q4MZ"
          size={14}
          style={{ fontFamily: "var(--font-mono)" }}
          readOnly={action.isPending}
          value={text}
          onChange={onChange}
          onKeyDown={(event) => {
            if (isPlainEnter(event)) void check();
          }}
        />
        <span className={look.hint}>
          Ask a room&apos;s owner or manager for one. It works for up to 24 hours.
        </span>
      </div>
      {action.isPending ? (
        <>
          <p className={look.line} role="status">
            <Mark shape="half" /> Checking the code with the person who made it…
          </p>
          <div className={look.buttons}>
            <Button onClick={props.onCancelCheck}>Cancel</Button>
          </div>
        </>
      ) : (
        <>
          <div className={look.buttons}>
            <Button
              primary
              awaitsInput={!isReady}
              quietReason={isReady ? undefined : NOT_READY}
              onClick={() => void check()}
            >
              Check code
            </Button>
            <Button onClick={cancel}>Cancel</Button>
          </div>
          {!isReady && <p className={look.reason}>{NOT_READY}</p>}
        </>
      )}
      <ActionLine action={action} />
    </div>
  );
}
