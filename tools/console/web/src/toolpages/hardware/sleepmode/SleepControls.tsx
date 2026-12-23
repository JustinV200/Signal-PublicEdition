// The Sleep mode controls (ds6 spec 3). Awake: `Sleep now` and the `wake at` field; a submit (the
// button, or Enter in the field) asks in place first, because the click darkens the screen the
// reader is looking at, and only a Yes posts `sleep.on` with the wake time. Asleep: `Wake`, which
// never asks. One outcome sits beside them; a done Sleep now shows nothing (the dark screens
// say it), and a wake time the server refuses reads as `✗ failed: …` there.
import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import type { ActionArgs, ActionName } from "../../../api";
import { usePendingActions, useStore } from "../../../state";
import { Button, ConfirmInPlace } from "../../../ui";
import { ActionOutcome } from "../shared/ActionOutcome";
import { useActionOutcome } from "../shared/useActionOutcome";
import { confirmQuestion, sleepOnArgs } from "./sleepWords";
import styles from "./sleepmode.module.css";

const SLEEP_ACTIONS: ReadonlySet<ActionName> = new Set(["sleep.on", "sleep.off"]);
const isSleepSlot = () => true;
const WAKE_CAPTION = "leave empty for no wake time";
const WAKE_NOW_CAPTION = "Brings the screens and lights back. Safe any time.";

interface FormProps {
  wakeText: string;
  onWakeText: (text: string) => void;
  /** The wake time being confirmed, or null when no question is open. */
  asking: string | null;
  isPending: boolean;
  onSubmit: () => void;
  onYes: () => void;
  onNo: () => void;
}

/** The awake row (no state of its own: the container holds it). */
export function SleepNowForm(props: FormProps) {
  const { wakeText, onWakeText, asking, isPending, onSubmit, onYes, onNo } = props;
  if (asking !== null) {
    return (
      <ConfirmInPlace question={confirmQuestion(asking)} onYes={onYes} onNo={onNo} keys="window" />
    );
  }
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit();
  };
  return (
    <form className={styles.sleepForm} onSubmit={submit}>
      <Button primary onClick={onSubmit} pending={isPending}>
        Sleep now
      </Button>
      <label className={styles.wakeLabel}>
        wake at
        <input
          className={styles.wakeField}
          type="time"
          value={wakeText}
          onChange={(event) => onWakeText(event.target.value)}
        />
      </label>
      <span className={styles.caption}>{WAKE_CAPTION}</span>
    </form>
  );
}

/** The controls row with its outcome. */
export function SleepControls({ isAsleep }: { isAsleep: boolean }) {
  const { sender } = useStore();
  const pending = usePendingActions();
  const [wakeText, setWakeText] = useState("");
  const [asking, setAsking] = useState<string | null>(null);
  const request = useCallback(
    (action: ActionName, args?: ActionArgs) => {
      if (action === "sleep.on") setAsking(args?.wakeAt ?? "");
      else void sender.runAction(action);
    },
    [sender],
  );
  const controls = useActionOutcome(SLEEP_ACTIONS, isSleepSlot, request);
  // A done Sleep now says nothing: the dark screens do (the server's words are for Home's chat).
  const isQuiet =
    controls.outcome?.status === "done" && controls.outcome.origin.action === "sleep.on";
  const onYes = () => {
    void sender.runAction("sleep.on", sleepOnArgs(asking ?? ""));
    setAsking(null);
  };
  return (
    <div className={styles.controls}>
      {isAsleep ? (
        <span className={styles.wakeRow}>
          <Button primary onClick={() => request("sleep.off")} pending={pending.has("sleep.off")}>
            Wake
          </Button>
          <span className={styles.caption}>{WAKE_NOW_CAPTION}</span>
        </span>
      ) : (
        <SleepNowForm
          wakeText={wakeText}
          onWakeText={setWakeText}
          asking={asking}
          isPending={pending.has("sleep.on")}
          onSubmit={() => request("sleep.on", sleepOnArgs(wakeText))}
          onYes={onYes}
          onNo={() => setAsking(null)}
        />
      )}
      <ActionOutcome {...controls} outcome={isQuiet ? null : controls.outcome} />
    </div>
  );
}
