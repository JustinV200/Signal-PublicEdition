// The needs-info questions' words, pure: the head, who asked, the retry line, the result line
// after an answer or a skip and the older-rows note. Company, title and the answer are text from
// outside or typed by the owner: they go into words as text only, and a long answer is cut.
import { dayTimeWords } from "../jobhuntWords";
import { noRunReason } from "../settings/settingsWords";
import type { AppRef, QuestionsResult, QuestionsView } from "./parseQuestions";

/** How many characters of a quoted answer the result line shows. */
const QUOTE_CHARS = 60;
/** Applications named in a line before `and N more`. */
const NAMED = 3;

/** A result line: a shape (always a check here) and its words. */
export interface QuestionWords {
  shape: "check";
  text: string;
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** `Globex — Forward Deployed Engineer`, or just the company when there is no title. */
export const appLabel = (app: AppRef) =>
  app.title ? `${app.company} — ${app.title}` : app.company;

/** `Needs your answer · 3`. */
export const headWords = (view: QuestionsView) => `Needs your answer · ${view.questions.length}`;

/** The card's `Asked by` line: its words, the applications to list now and the Show more words. */
export function askedByWords(asked: readonly AppRef[], shown: number) {
  const head = asked.length === 1 ? "Asked by" : `Asked by ${asked.length} applications`;
  const hidden = Math.max(0, asked.length - shown);
  return { head, visible: asked.slice(0, shown), moreWords: hidden ? `Show ${hidden} more` : null };
}

/** `Globex and Initech`, `Globex, Initech and Northwind`, `Globex, Initech, Northwind and 2 more` (companies once). */
function companiesWords(apps: readonly AppRef[]): string {
  const names = [...new Set(apps.map((app) => app.company))];
  const listed = names.slice(0, NAMED);
  const rest = names.length - listed.length;
  const all = rest > 0 ? [...listed, `${rest} more`] : listed;
  return all.length < 2 ? all.join("") : `${all.slice(0, -1).join(", ")} and ${all.at(-1)}`;
}

/** When the retry happens: `on the next run, Thu 14:00`, or why no run is planned. */
function whenWords(view: QuestionsView, now: number): string {
  if (view.nextRun) return `on the next run, ${dayTimeWords(view.nextRun, now)}`;
  return `when runs start again (no run planned: ${noRunReason(view.task, view.paused)})`;
}

/** The retry line's words, or null when nothing waits to retry. */
export function retryWords(view: QuestionsView, now: number = Date.now()): string | null {
  if (view.retry.length === 0) return null;
  const count = plural(view.retry.length, "application", "applications");
  return `${count} will retry ${whenWords(view, now)}: ${companiesWords(view.retry)}`;
}

const quoted = (value: string) =>
  `"${value.length > QUOTE_CHARS ? `${value.slice(0, QUOTE_CHARS)}…` : value}"`;

/** The line after an answer: saved (and what retries), or already there. */
export function answerResultWords(
  result: QuestionsResult,
  value: string,
  view: QuestionsView,
  now: number = Date.now(),
): QuestionWords {
  if (!result.changed) return { shape: "check", text: "Already in profile.md." };
  const saved = `Saved to profile.md: ${quoted(value)}.`;
  if (result.retry.length === 0) {
    return { shape: "check", text: `${saved} Those applications still wait on other questions.` };
  }
  const who = companiesWords(result.retry);
  return { shape: "check", text: `${saved} ${who} will retry ${whenWords(view, now)}.` };
}

/** The line after skipping one application. */
export function skipResultWords(app: AppRef): QuestionWords {
  return { shape: "check", text: `Skipped ${appLabel(app)}. Runs won't retry it.` };
}

/** The note about needs-info rows with no question listed yet, or null for none. */
export function unregisteredWords(count: number): string | null {
  if (count <= 0) return null;
  const rows =
    count === 1
      ? "1 older needs-info application has no question"
      : `${count} older needs-info applications have no questions`;
  return `${rows} listed yet; the next run adds them.`;
}
