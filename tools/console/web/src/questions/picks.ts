// The dialog's pick logic, pure: what is picked for each question, the answer a
// pick makes, and the words on the Answer button. The dialog keeps one Pick per
// asked question and sends one answer for all of them (ds2 6.1). A room agent's
// question is stricter: nothing starts picked, Enter only picks (the Answer button
// sends), and an ask that repeats a question's text can only be skipped.
import type { AskedQuestion, QuestionAnswers } from "../api";

/** What is picked for one question. */
export interface Pick {
  /** Indexes into the question's options, ascending. */
  chosen: readonly number[];
  /** Other is picked (its text is the answer, or one more item for a pick-any). */
  isOther: boolean;
  otherText: string;
}

/** The answer route's cap on one key or value (the daemon's). */
export const MAX_ANSWER_CHARS = 2000;
/** The Answer button's label is cut to this many characters, ending in `…`. */
export const ANSWER_LABEL_MAX_CHARS = 24;
const ANSWER_SEPARATOR = ", ";
const PART_SEPARATOR = "; ";

/** The recommended option picked when its label is one of the options; else nothing. */
export function initialPick(asked: AskedQuestion): Pick {
  const index = asked.options.findIndex((option) => option.label === asked.recommended);
  return { chosen: index < 0 ? [] : [index], isOther: false, otherText: "" };
}

/** Each question's pick as the dialog opens; a room's question starts with nothing picked. */
export function startingPicks(asked: readonly AskedQuestion[], isFromRoom: boolean): Pick[] {
  return asked.map((question) =>
    isFromRoom ? { chosen: [], isOther: false, otherText: "" } : initialPick(question),
  );
}

/** Whether two questions share a text, so answers keyed by it would lose one. */
export function hasRepeatedText(asked: readonly AskedQuestion[]): boolean {
  return new Set(asked.map((question) => question.question)).size < asked.length;
}

/**
 * What Enter does on an option or Other's button (`option`), or in Other's field (null):
 * the question's pick afterwards, and whether to send. An option already picked stays so.
 */
export function enterPick(
  pick: Pick,
  asked: AskedQuestion,
  option: number | "other" | null,
  isFromRoom: boolean,
): { pick: Pick; isSend: boolean } {
  const isSend = !isFromRoom;
  if (option === null) return { pick, isSend };
  const isPicked = option === "other" ? pick.isOther : pick.chosen.includes(option);
  if (isPicked) return { pick, isSend };
  const next = option === "other" ? chooseOther(pick, asked) : choose(pick, asked, option);
  return { pick: next, isSend };
}

/** Option `index` picked: replaces the pick for a pick-one, toggles for a pick-any. */
export function choose(pick: Pick, asked: AskedQuestion, index: number): Pick {
  if (!asked.multiSelect) return { ...pick, chosen: [index], isOther: false };
  const isOn = pick.chosen.includes(index);
  const chosen = isOn ? pick.chosen.filter((i) => i !== index) : [...pick.chosen, index];
  return { ...pick, chosen: [...chosen].sort((a, b) => a - b) };
}

/** Other picked: replaces the pick for a pick-one, toggles for a pick-any. */
export function chooseOther(pick: Pick, asked: AskedQuestion): Pick {
  if (!asked.multiSelect) return { ...pick, chosen: [], isOther: true };
  return { ...pick, isOther: !pick.isOther };
}

/** Other's text typed: non-blank text picks Other; blank leaves the pick as it was. */
export function typeOther(pick: Pick, asked: AskedQuestion, text: string): Pick {
  const next = { ...pick, otherText: text };
  return text.trim() ? chooseOtherOn(next, asked) : next;
}

/** Other on (never toggled off): a pick-one drops its option. */
function chooseOtherOn(pick: Pick, asked: AskedQuestion): Pick {
  return { ...pick, chosen: asked.multiSelect ? pick.chosen : [], isOther: true };
}

/** The picked option labels, in option order. */
function pickedLabels(pick: Pick, asked: AskedQuestion): string[] {
  return pick.chosen.map((index) => asked.options[index]?.label).filter(Boolean);
}

/**
 * The answer a pick makes: a pick-one's label or Other's trimmed text; a pick-any's labels
 * in option order, then Other's text, joined `, `. Null when nothing is picked, or Other is
 * picked but blank.
 */
export function answerOf(pick: Pick, asked: AskedQuestion): string | null {
  const other = pick.otherText.trim();
  if (pick.isOther && !other) return null;
  const parts = [...pickedLabels(pick, asked), ...(pick.isOther ? [other] : [])];
  return parts.length === 0 ? null : parts.join(ANSWER_SEPARATOR);
}

/** Every question's answer keyed by its text; null unless each has one (one Answer sends all). */
export function answersOf(
  asked: readonly AskedQuestion[],
  picks: readonly Pick[],
): QuestionAnswers | null {
  const entries: [string, string][] = [];
  for (const [index, question] of asked.entries()) {
    const answer = picks[index] ? answerOf(picks[index], question) : null;
    if (answer === null) return null;
    entries.push([question.question, answer]);
  }
  return Object.fromEntries(entries);
}

/** `answersOf`, but never for a room's ask that repeats a question's text. */
export function answersToSend(
  asked: readonly AskedQuestion[],
  picks: readonly Pick[],
  isFromRoom: boolean,
): QuestionAnswers | null {
  return isFromRoom && hasRepeatedText(asked) ? null : answersOf(asked, picks);
}

/** One question's part of the button: the answer, or `N picked` for a pick-any. */
function labelPart(pick: Pick, asked: AskedQuestion): string | null {
  const answer = answerOf(pick, asked);
  if (answer === null || !asked.multiSelect) return answer;
  return `${pickedLabels(pick, asked).length + (pick.isOther ? 1 : 0)} picked`;
}

/** The words after `Answer:` (parts joined `; `, cut to 24); null unless every question has an answer. */
export function answerButtonLabel(
  asked: readonly AskedQuestion[],
  picks: readonly Pick[],
): string | null {
  const parts = asked.map((question, index) =>
    picks[index] ? labelPart(picks[index], question) : null,
  );
  if (parts.some((part) => part === null)) return null;
  const label = parts.join(PART_SEPARATOR);
  return label.length > ANSWER_LABEL_MAX_CHARS
    ? `${label.slice(0, ANSWER_LABEL_MAX_CHARS - 1)}…`
    : label;
}
