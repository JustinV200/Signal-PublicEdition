// The Run now question, asked in place (ds4 comms spec 3): `Start a digest run now? ...` with
// Yes (`y`) and No (`n` or Escape), through the console's shared confirm. Yes posts the start;
// a refusal (the lock is held) or a failed request is reported to the block, which words it.
import { isDict, postToolAction, stringOr } from "../../../api";
import { ConfirmInPlace } from "../../../ui";

const RUN_PATH = "/api/tools/mail-digest/run";
const QUESTION = "Start a digest run now? It runs Claude once (a minute or two) and edits life/.";
const NOT_STARTED = "it didn't start";

interface RunNowConfirmProps {
  /** Closes the question (No, Escape, or after Yes). */
  onClose: () => void;
  /** The run started: the page re-reads. */
  onStarted: () => void;
  /** The run didn't start; `words` say why. */
  onRefused: (words: string) => void;
}

/** The question and its two answers. */
export function RunNowConfirm({ onClose, onStarted, onRefused }: RunNowConfirmProps) {
  const start = async () => {
    try {
      const reply = await postToolAction(RUN_PATH, {});
      if (isDict(reply) && reply.started === true) onStarted();
      else onRefused(isDict(reply) ? stringOr(reply.words, NOT_STARTED) : NOT_STARTED);
    } catch (failure) {
      onRefused(failure instanceof Error ? failure.message : String(failure));
    }
    onClose();
  };
  return <ConfirmInPlace question={QUESTION} onYes={start} onNo={onClose} />;
}
