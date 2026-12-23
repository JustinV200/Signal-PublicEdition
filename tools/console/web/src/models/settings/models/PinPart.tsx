// An abliterated model's row, below its name: pin its file, watch the check, say yes to
// exactly what was found, or forget the pin.
import { useEffect, useId, useRef, useState } from "react";
import type { FocusEvent } from "react";
import { pinModel } from "../../../api";
import type { CatalogModel, PinAction, PinState } from "../../../api";
import { Button, formatSize } from "../../../ui";
import { GrantQuestion } from "../GrantQuestion";
import { Line } from "../Line";
import styles from "../settings.module.css";
import { useSave } from "../useSave";
import { CHANGED, checkingWords, MEANS, NOT_PINNED, pinnedWords } from "./pinWords";

const POLL_MS = 3000;
const GIB = 1024 ** 3;

// Model files run to many gigabytes, past formatSize's largest unit.
const fileSize = (bytes: number) =>
  bytes < GIB ? formatSize(bytes) : `${(bytes / GIB).toFixed(1)} GB`;

interface PinPartProps {
  model: CatalogModel;
  pin: PinState;
  normalName: string | null;
  refresh: () => Promise<boolean>;
}

export function PinPart({ model, pin, normalName, refresh }: PinPartProps) {
  const { run, problem, isSaving } = useSave();
  const part = useRef<HTMLDivElement>(null);
  // Whether focus was last in here. A button that leaves with its state drops focus on the
  // page without React reporting a blur, so this stays true; moving away turns it off.
  const hadFocus = useRef(false);
  const isFocusLost = () => hadFocus.current && document.activeElement === document.body;
  const isFocusHere = () => isFocusLost() || !!part.current?.contains(document.activeElement);
  const onBlur = (event: FocusEvent<HTMLDivElement>) => {
    if (!event.currentTarget.contains(event.relatedTarget)) hadFocus.current = false;
  };
  const act = (action: PinAction, shown?: { sha256: string; uploader: string }) => {
    if (isSaving) return;
    void run(async () => {
      try {
        await pinModel(model.ref, action, shown);
      } finally {
        // A refusal too: the file may have been checked again, and its new hash has to show.
        await refresh();
      }
    });
  };
  useEffect(() => {
    if (pin.state !== "checking") return;
    const timer = setInterval(() => void refresh(), POLL_MS);
    return () => clearInterval(timer);
  }, [pin.state, refresh]);
  // The approval focuses its own Cancel. Other states take the part itself, so that a held
  // Enter doesn't press the next button.
  useEffect(() => {
    if (isFocusLost()) part.current?.focus();
  }, [pin.state]);

  const button = (words: string, action: PinAction) => (
    <Button title={`${words}: ${model.label}`} onClick={() => act(action)}>
      {words}
    </Button>
  );
  return (
    <div
      ref={part}
      className={styles.pinPart}
      role="group"
      aria-label={`File of ${model.label}`}
      tabIndex={-1}
      onFocus={() => (hadFocus.current = true)}
      onBlur={onBlur}
    >
      {pin.state === "none" && (
        <>
          <Line shape="ring">{NOT_PINNED}</Line>
          {button("Pin its file", "start")}
        </>
      )}
      {pin.state === "checking" && (
        <>
          <Line shape="half">{checkingWords(pin.since)}</Line>
          {button("Stop checking", "stop")}
        </>
      )}
      {pin.state === "to_approve" && (
        <Approval
          pin={pin}
          mayTakeFocus={isFocusHere}
          onYes={(uploader) => act("approve", { sha256: pin.sha256, uploader })}
          onNo={() => act("stop")}
        />
      )}
      {pin.state === "pinned" && (
        <>
          <Line shape="check">{pinnedWords(pin, normalName)}</Line>
          {button("Unpin", "unpin")}
        </>
      )}
      {pin.state === "changed" && (
        <>
          <Line shape="cross" role="alert">
            {CHANGED}
          </Line>
          {button("Pin it again", "start")}
        </>
      )}
      {pin.state === "cant_check" && (
        <>
          <Line shape="cross" role="alert">{`Not pinned: ${pin.problem}`}</Line>
          {button("Try again", "start")}
        </>
      )}
      {problem && (
        <Line shape="cross" role="alert">
          {problem}
        </Line>
      )}
    </div>
  );
}

interface ApprovalProps {
  pin: PinState;
  mayTakeFocus?: () => boolean;
  onYes: (uploader: string) => void;
  onNo: () => void;
}

/** What was found, in full, marked as the file's own and shown as plain text. */
export function Approval({ pin, mayTakeFocus, onYes, onNo }: ApprovalProps) {
  const id = useId();
  const [typed, setTyped] = useState("");
  const uploader = pin.uploader || typed.trim();
  const more = pin.moreFiles > 0 ? ` and ${pin.moreFiles} more` : "";
  return (
    <GrantQuestion
      title="Let Signal run this file?"
      yes="Yes, pin it"
      no="Cancel"
      yesOff={uploader ? undefined : "say who made it first"}
      mayTakeFocus={mayTakeFocus}
      onYes={() => onYes(uploader)}
      onNo={onNo}
    >
      <dl className={styles.fileFacts}>
        <dt>File</dt>
        <dd>{pin.file ? `${pin.file}${more}, ${fileSize(pin.size)}` : "The server's own copy"}</dd>
        <dt>
          <label htmlFor={id}>Uploader</label>
        </dt>
        <dd>
          {pin.uploader ? (
            `${pin.uploader} (from the folder name)`
          ) : (
            <input id={id} value={typed} onChange={(event) => setTyped(event.target.value)} />
          )}
        </dd>
        <dt>SHA-256</dt>
        <dd>
          <code>{pin.sha256}</code>
        </dd>
      </dl>
      <p className={styles.hint}>{MEANS}</p>
    </GrantQuestion>
  );
}
