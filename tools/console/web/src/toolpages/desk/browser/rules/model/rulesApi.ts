// The Browser rules' three requests (read, save, try a pattern) and the words for a save's answer.
// The server answers 200 with `{ok: false, reason, ...}` for every refusal, so `saveOutcome`
// tells Deny, no answer, a stale read and a bad field apart. Only `saveRules` can write.
import { getToolJson, isDict, postToolAction, stringOr } from "../../../../../api";
import { parseRulesRead, toWire } from "./rulesModel";
import type { ProfileId, Rules, RulesRead } from "./rulesModel";

const RULES_PATH = "/api/tools/browser/rules";
/** The desktop dialog waits this long before it counts as Deny (the tool's own limit). */
export const DIALOG_WAIT_S = 120;

export const ALLOWED_WORDS = "✓ Allowed on the desktop and saved.";
export const STRICTER_WORDS = "✓ Saved. Every change was stricter, so no dialog was needed.";
export const NOTHING_WORDS = "Nothing to save.";
export const DENIED_WORDS = "✗ Denied on the desktop: nothing changed.";
export const NO_ANSWER_WORDS = `✗ No answer in ${DIALOG_WAIT_S} s: nothing changed.`;
export const FIX_FIELDS_WORDS = "✗ Not saved: fix the marked fields";

/** What `POST /api/tools/browser/rules` answered. */
export interface SaveReply {
  isOk: boolean;
  isAsked: boolean;
  isChanged: boolean;
  isTimedOut: boolean;
  reason: string;
  words: string;
  errors: Record<string, string>;
}

/** A save's result in the page's words, and the tool's per-field refusals. */
export interface SaveOutcome {
  isSaved: boolean;
  words: string;
  fieldErrors: Record<string, string>;
}

/** The profile's `show` answer; throws with words when it can't be read. */
export async function readRules(profile: ProfileId): Promise<RulesRead> {
  const read = parseRulesRead(await getToolJson(`${RULES_PATH}?profile=${profile}`));
  if (!read) throw new Error("the browser tool's answer wasn't the rules");
  return read;
}

function parseSaveReply(raw: unknown): SaveReply {
  const body = isDict(raw) ? raw : {};
  const errors = isDict(body.errors) ? body.errors : {};
  return {
    isOk: body.ok === true,
    isAsked: body.asked === true,
    isChanged: body.changed === true,
    isTimedOut: body.timed_out === true,
    reason: stringOr(body.reason, ""),
    words: stringOr(body.words, ""),
    errors: Object.fromEntries(
      Object.entries(errors).filter(
        (pair): pair is [string, string] => typeof pair[1] === "string",
      ),
    ),
  };
}

/** Words one save answer. */
export function saveOutcome(reply: SaveReply): SaveOutcome {
  const fieldErrors: Record<string, string> = {};
  const refuse = (words: string, errors = fieldErrors): SaveOutcome => ({
    isSaved: false,
    words,
    fieldErrors: errors,
  });
  if (reply.isOk) {
    const words = !reply.isChanged ? NOTHING_WORDS : reply.isAsked ? ALLOWED_WORDS : STRICTER_WORDS;
    return { isSaved: true, words, fieldErrors };
  }
  if (reply.reason === "denied") return refuse(reply.isTimedOut ? NO_ANSWER_WORDS : DENIED_WORDS);
  if (reply.reason === "invalid" && Object.keys(reply.errors).length > 0) {
    return refuse(FIX_FIELDS_WORDS, reply.errors);
  }
  return refuse(`✗ ${reply.words || "the browser tool gave no reason"}`);
}

/** Sends `rules` for `profile`; a failed request reads `✗ <message>`. The tool's dialog may wait up to 2 minutes. */
export async function saveRules(
  profile: ProfileId,
  rules: Rules,
  baseHash: string,
): Promise<{ outcome: SaveOutcome; reason: string }> {
  try {
    const body = { profile, rules: toWire(rules), base_hash: baseHash };
    const reply = parseSaveReply(await postToolAction(RULES_PATH, body));
    return { outcome: saveOutcome(reply), reason: reply.reason };
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return { outcome: { isSaved: false, words: `✗ ${message}`, fieldErrors: {} }, reason: "" };
  }
}

/** What trying a pattern answered: a yes/no, or the tool's words for why it can't run. */
export type TryResult = { kind: "answer"; matches: boolean } | { kind: "refused"; words: string };

/** Runs `pattern` on `text` in the tool's child process (never here). */
export async function tryPattern(pattern: string, text: string): Promise<TryResult> {
  try {
    const raw = await postToolAction(`${RULES_PATH}/test-pattern`, { pattern, text });
    if (isDict(raw) && raw.ok === true) return { kind: "answer", matches: raw.matches === true };
    return {
      kind: "refused",
      words: stringOr(isDict(raw) ? raw.words : null, "couldn't test the pattern"),
    };
  } catch (error) {
    return { kind: "refused", words: error instanceof Error ? error.message : String(error) };
  }
}
