// The cancel question, asked in place (ds3 agents spec 3): `Cancel this run? Its work so
// far stays in its folder.` with Yes (`y`) and No (`n`). It uses the console's shared confirm
// (Escape is No too, as on every other page). Yes posts the cancel, shows `Working…`, then asks
// the page to re-read; a refusal reads `failed: <why>`.
import { partError, postToolAction } from "../../../api";
import { ConfirmInPlace } from "../../../ui";

const CANCEL_PATH = "/api/tools/analysis-chamber/cancel";
const QUESTION = "Cancel this run? Its work so far stays in its folder.";

interface CancelConfirmProps {
  runId: string;
  /** Closes the question (No, or after a cancel that worked). */
  onClose: () => void;
  /** Re-reads the page after a cancel. */
  onCancelled: () => void;
  /** Reports a refused cancel, shown under the row. */
  onFailed: (words: string) => void;
}

/** The question and its two answers. */
export function CancelConfirm({ runId, onClose, onCancelled, onFailed }: CancelConfirmProps) {
  const cancel = async () => {
    try {
      await postToolAction(CANCEL_PATH, { run: runId });
      onCancelled();
    } catch (failure) {
      onFailed(partError(failure instanceof Error ? failure.message : String(failure)).error);
    }
    onClose();
  };
  return <ConfirmInPlace question={QUESTION} onYes={cancel} onNo={onClose} />;
}
