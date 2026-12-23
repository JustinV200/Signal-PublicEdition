// The Job hunt page's questions routes for the mock (questions-data.mjs holds the data): GET
// /api/tools/jobhunt/questions, POST .../answer and POST .../skip, in memory only (nothing here
// touches a real file). Answers are shared with Home's Needs you list (needsyou/jobhunt-link.mjs).
// The checks are the server's, in short: a bad answer is a 400 `{error}` in words.
//   --jobhunt-questions default      six questions, three unlisted older rows
//   --jobhunt-questions empty        nothing to answer (the section isn't shown)
//   --jobhunt-questions conflict     the first answer meets a different line in profile.md (409);
//                                    Replace (replace: true) then saves it
//   --jobhunt-questions error        the read fails (502)
//   --jobhunt-questions slow         every POST waits 1.5 s (buttons read `Working…`)
//   --jobhunt-questions paused       runs are paused: no next run, one application ready to retry
//   --jobhunt-questions unavailable  this edition has no questions CLI
import { markAnswered } from "../../../needsyou/jobhunt-link.mjs";
import { QUESTIONS, viewFor } from "./questions-data.mjs";

const SLOW_MS = 1500;
const BASE = "/api/tools/jobhunt/questions";
const DECLINE = "Decline to answer";
const MAX_TEXT = 500;
const MAX_LONG = 1000;
const NOT_AVAILABLE = "This edition's job runner has no questions CLI yet.";
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** The refusal in the server's words (brief's own checks), or null when `value` fits `question`. */
function refusal(question, value) {
  if (typeof value !== "string" || value.trim() === "") return "an answer needs some text";
  if (value.trim() === DECLINE) return null;
  const word = value.trim().toLowerCase();
  const { kind, options } = question;
  if (kind === "yes_no" && !["yes", "no"].includes(word)) return "answer yes or no";
  if (kind === "choice" && !options.includes(value)) return `pick one of: ${options.join(", ")}`;
  if (kind === "date" && !/^\d{4}-\d{2}-\d{2}$/.test(value.trim()))
    return "answer a date as YYYY-MM-DD";
  if (kind === "text" && value.length > MAX_TEXT)
    return `answer in ${MAX_TEXT} characters or fewer`;
  if (kind === "long_text" && value.length > MAX_LONG)
    return `answer in ${MAX_LONG} characters or fewer`;
  return null;
}

/** profile.md's line for an answer, as jobhunt writes it. */
const line = (question, value, date) =>
  `- Form question "${question.text.replaceAll('"', "'")}": ${value} (owner, ${date}) <!-- ${question.id} -->`;

/** @returns a handler `(req, res, url, {json, readJson}) => Promise<boolean>`. */
export function makeJobhuntQuestions({ getScenario, record }) {
  const skipped = new Set();
  let hasClashed = false;

  const view = () => viewFor(skipped, getScenario());

  /** The question's applications that become ready to retry once it is answered. */
  function readyAfter(before, after) {
    const had = new Set(before.retry.map((row) => row.url));
    return after.retry.filter((row) => !had.has(row.url));
  }

  function answer(body) {
    const question = QUESTIONS.find((candidate) => candidate.id === body.id);
    if (!question) return [400, { error: `no question ${String(body.id)}` }];
    const refused = refusal(question, body.value);
    if (refused) return [400, { error: refused }];
    if (getScenario() === "conflict" && !hasClashed && body.replace !== true) {
      hasClashed = true;
      const old = line(question, "none", "2026-12-01");
      const next = line(question, body.value.trim(), new Date().toLocaleDateString("en-CA"));
      return [
        409,
        {
          error: `profile.md already has a different answer to ${question.id}`,
          conflict: { id: question.id, old, new: next },
        },
      ];
    }
    const before = view();
    markAnswered(question.id);
    record("answer", `answered ${question.id}`);
    const after = view();
    return [
      200,
      {
        ...after,
        result: { id: question.id, changed: true, retry: readyAfter(before, after) },
        warnings: [],
      },
    ];
  }

  function skip(body) {
    const known = QUESTIONS.some((question) => question.asked.some((app) => app.url === body.url));
    if (!known) return [400, { error: "no registered question for that application" }];
    skipped.add(body.url);
    record("skip", "skipped an application");
    return [200, { ...view(), result: { url: body.url, changed: true }, warnings: [] }];
  }

  return {
    async handle(req, res, url, { json, readJson }) {
      if (!url.pathname.startsWith(BASE)) return false;
      const scenario = getScenario();
      if (req.method === "GET" && url.pathname === BASE) {
        if (scenario === "unavailable")
          return (json(res, 200, { available: false, words: NOT_AVAILABLE }), true);
        if (scenario === "error")
          return (json(res, 502, { error: "jobhunt questions list didn't answer in 60 s" }), true);
        return (json(res, 200, { available: true, ...view() }), true);
      }
      if (req.method !== "POST") return false;
      const action = { [`${BASE}/answer`]: answer, [`${BASE}/skip`]: skip }[url.pathname];
      if (!action) return false;
      const body = await readJson(req);
      if (scenario === "slow") await wait(SLOW_MS);
      const [status, reply] = action(body);
      json(res, status, reply);
      return true;
    },
  };
}
