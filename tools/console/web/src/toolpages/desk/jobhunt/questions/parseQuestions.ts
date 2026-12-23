// Parses the needs-info questions JSON (GET /api/tools/jobhunt/questions and the answer / skip
// replies, which are the same view plus `result` and `warnings`) at the page's boundary. The
// question text, options, company and title come from job sites: they are only ever rendered as
// text, and every field passes a check here first. Anything odd reads as empty or null.
import { dictList, isDict, numberOrNull, stringOr } from "../../../../api";

export type QuestionKind = "yes_no" | "choice" | "text" | "long_text" | "date";
const KINDS: readonly QuestionKind[] = ["yes_no", "choice", "text", "long_text", "date"];
export type TaskState = "on" | "off" | "missing" | "unknown";
const TASKS: readonly TaskState[] = ["on", "off", "missing"];
/** A choice needs at least two labels to be a choice (brief's limit). */
const MIN_OPTIONS = 2;

/** One application that asked a question (or that is waiting on answers). */
export interface AppRef {
  url: string;
  company: string;
  title: string;
}

export interface JobQuestion {
  id: string;
  text: string;
  kind: QuestionKind;
  /** The choices (kind `choice` only). */
  options: string[];
  /** What the form listed, for display (a text question may carry them). */
  formOptions: string[];
  asked: AppRef[];
}

export interface QuestionsView {
  questions: JobQuestion[];
  /** needs-info applications whose every question is answered: they retry on the next run. */
  retry: AppRef[];
  /** Older needs-info applications with no question registered yet. */
  unregistered: number;
  nextRun: string | null;
  task: TaskState;
  paused: boolean;
}

/** What an answer or skip reply adds to the view. */
export interface QuestionsResult {
  changed: boolean;
  /** The applications that this answer made ready to retry. */
  retry: AppRef[];
}

export type QuestionsRead =
  | { available: false; words: string }
  | { available: true; view: QuestionsView; result: QuestionsResult; warnings: string[] };

type Dict = Record<string, unknown>;

const strings = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];

/** An application, kept only with a url. */
function parseApp(row: Dict): AppRef[] {
  const url = stringOr(row.url, "");
  if (!url) return [];
  return [{ url, company: stringOr(row.company, ""), title: stringOr(row.title, "") }];
}

/** A question, kept only with an id and text; a choice with under two options reads as text. */
function parseQuestion(row: Dict): JobQuestion[] {
  const id = stringOr(row.id, "");
  const text = stringOr(row.text, "");
  const asked = dictList(row.asked).flatMap(parseApp);
  if (!id || !text || asked.length === 0) return [];
  const given = KINDS.find((kind) => kind === row.kind) ?? "text";
  const options = strings(row.options);
  const kind = given === "choice" && options.length < MIN_OPTIONS ? "text" : given;
  return [
    {
      id,
      text,
      kind,
      options: kind === "choice" ? options : [],
      formOptions: strings(row.form_options),
      asked,
    },
  ];
}

function parseView(raw: Dict): QuestionsView | null {
  if (!Array.isArray(raw.questions) || !Array.isArray(raw.retry)) return null;
  return {
    questions: dictList(raw.questions).flatMap(parseQuestion),
    retry: dictList(raw.retry).flatMap(parseApp),
    unregistered: numberOrNull(raw.unregistered) ?? 0,
    nextRun: stringOr(raw.next_run, null),
    task: TASKS.find((task) => task === raw.task) ?? "unknown",
    paused: raw.paused === true,
  };
}

/** The GET reply or a POST reply, or null when it isn't the view's shape. */
export function parseQuestions(raw: unknown): QuestionsRead | null {
  if (!isDict(raw)) return null;
  if (raw.available === false) return { available: false, words: stringOr(raw.words, "") };
  const view = parseView(raw);
  if (!view) return null;
  const result = isDict(raw.result) ? raw.result : {};
  return {
    available: true,
    view,
    result: { changed: result.changed !== false, retry: dictList(result.retry).flatMap(parseApp) },
    warnings: strings(raw.warnings),
  };
}

/** A 409's `{old, new}` profile.md lines, or null when the body has none. */
export function parseConflict(body: Dict | null): { old: string; new: string } | null {
  const conflict = body && isDict(body.conflict) ? body.conflict : null;
  const old = stringOr(conflict?.old, "");
  const next = stringOr(conflict?.new, "");
  return old && next ? { old, new: next } : null;
}
