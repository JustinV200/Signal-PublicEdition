// The Audio hub's state row (ds6 spec 1): the state as a word and a mark, the phase and who
// started it after it, and on the right the one button whose label follows the state
// (Start voice while stopped, Stop voice while running or starting). Its outcome lands left of
// it. Voice never asks first. A hub that is `starting` shows the half mark and a warning tone.
import { useCallback } from "react";
import type { ActionName, VoiceState } from "../../../api";
import { usePendingActions, useStore, voiceButton } from "../../../state";
import { Button, Mark } from "../../../ui";
import { ActionOutcome } from "../shared/ActionOutcome";
import { useActionOutcome } from "../shared/useActionOutcome";
import { voiceStateWords } from "./voiceWords";
import styles from "./audiohub.module.css";

const VOICE_ACTIONS: ReadonlySet<ActionName> = new Set(["voice.start", "voice.stop"]);
const isVoiceSlot = () => true;

/** The row. */
export function VoiceStateRow({ voice }: { voice: VoiceState | undefined }) {
  const { sender } = useStore();
  const pending = usePendingActions();
  const request = useCallback((action: ActionName) => void sender.runAction(action), [sender]);
  const outcome = useActionOutcome(VOICE_ACTIONS, isVoiceSlot, request);
  const words = voiceStateWords(voice);
  const button = voiceButton(voice, pending);
  return (
    <div className={styles.stateRow}>
      <span className={`${styles.state} ${words.isWarn ? styles.warn : ""}`}>
        <Mark shape={words.mark} /> {words.word}
      </span>
      {words.detail && <span className={styles.detail}>· {words.detail}</span>}
      <span className={styles.actions}>
        <ActionOutcome {...outcome} />
        <Button primary onClick={() => request(button.action)} pending={button.pending}>
          {button.label}
        </Button>
      </span>
    </div>
  );
}
