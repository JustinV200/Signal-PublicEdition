// The status line's words for a Save and a Test run (ds7 3.7), and where a refusal's words go.
// Pure, so the tests can read them without a screen.
import type { HistoryRun, WriteReply } from "../../../../../api/scheduler";
import { CROSS_ITEM_KEYS } from "../events/model";
import { actionWords } from "../../data/actionWords";
import type { FormDraft } from "./draft";
import { countWords, splitErrors } from "./errorFields";
import type { SplitErrors } from "./errorFields";
import { actionOf } from "./toItem";

export const TEST_QUEUED_WORDS =
  "Queued a test run. The daemon runs it through its guards; the result shows here in a moment.";
export const TEST_NOT_TAKEN_WORDS = "Test run not run yet: the daemon hasn't taken it in 60 s.";

/** The most characters the save route takes in a summary (it answers 400 past this). */
export const MAX_SUMMARY_CHARS = 200;
const ELLIPSIS = "…";

/** The words `✓ Saved:` carries and the activity row keeps: the preview's words and the action's, cut to 200. */
export function summaryOf(draft: FormDraft, describe: string): string {
  const words = `${describe || draft.name || "a schedule"}, ${actionWords(actionOf(draft), (id) => id)}`;
  return words.length <= MAX_SUMMARY_CHARS
    ? words
    : `${words.slice(0, MAX_SUMMARY_CHARS - ELLIPSIS.length)}${ELLIPSIS}`;
}

export interface SaveOutcome {
  isSaved: boolean;
  /** The status line. */
  words: string;
  /** The words for each field the scheduler refused. */
  byField: SplitErrors["byField"];
  /** The saved item's id (a save that worked). */
  itemId: string | null;
}

/**
 * `✗ <lead>: N fields need fixing`, then each unplaced error as `<key>: <words>`. A refusal on
 * only a cross-item key (a loop, a self-feed) puts its words here instead of the count.
 */
function refusalWords(lead: string, reply: Extract<WriteReply, { ok: false }>): SaveOutcome {
  const { byField, other } = splitErrors(reply.errors);
  const fieldCount = Object.keys(byField).length;
  const keys = Object.keys(reply.errors);
  const isCrossItem = keys.length === 1 && CROSS_ITEM_KEYS.has(keys[0]) && !reply.error;
  const parts = isCrossItem
    ? [reply.errors[keys[0]]]
    : [
        ...(fieldCount > 0 ? [countWords(fieldCount)] : []),
        ...other,
        ...(reply.error ? [reply.error] : []),
      ];
  return { isSaved: false, words: `✗ ${lead}: ${parts.join("; ")}`, byField, itemId: null };
}

/** What a Save's reply means for the form: saved (with the item), or refused (with the fields). */
export function saveOutcome(reply: WriteReply, summary: string): SaveOutcome {
  if (reply.ok) {
    return {
      isSaved: true,
      words: `✓ Saved: ${summary}.`,
      byField: {},
      itemId: reply.item?.id ?? null,
    };
  }
  return refusalWords("Not saved", reply);
}

/** What a Test run's first reply means: queued (the run's id), or refused with field errors. */
export function testStartOutcome(reply: WriteReply): {
  requestId: string | null;
  words: string;
  byField: SplitErrors["byField"];
} {
  if (reply.ok && reply.request)
    return { requestId: reply.request.requestId, words: TEST_QUEUED_WORDS, byField: {} };
  if (reply.ok)
    return {
      requestId: null,
      words: "✗ Can't test it yet: the scheduler queued nothing",
      byField: {},
    };
  const { words, byField } = refusalWords("Can't test it yet", reply);
  return { requestId: null, words, byField };
}

/** The result line for a finished test run's history record. */
export function testResultWords(run: HistoryRun): string {
  if (run.result === "ran" || run.result === "ok") return `✓ Test run ran: ${run.reason}`;
  if (run.result === "skipped") return `○ Test run skipped: ${run.reason}`;
  return `✗ Test run failed: ${run.reason}`;
}
