// Canned needs-info questions for the mock's Job hunt page (mock-jobhunt-questions.mjs): the six
// default questions (one per look: yes/no, a grouped long text across three applications, a
// choice, a date, a text with the form's own options, and markup that must show as text) and the
// `view` object the console's `GET /api/tools/jobhunt/questions` returns.
import { answered } from "../../../needsyou/jobhunt-link.mjs";

const MS_PER_DAY = 86_400_000;
const NEXT_RUN_HOUR = 14;
const FALLBACK_HOUR = 9;
const at = (hour) => `2026-12-14T${String(hour).padStart(2, "0")}:00:00`;
const ask = (company, title, hour) => ({
  url: `https://jobs.example.com/${company.toLowerCase().replace(/\W+/g, "-")}-${title.toLowerCase().replace(/\W+/g, "-")}`,
  company,
  title,
  at: at(hour),
});

/** The six default questions, in the order the server sorts them (most applications first). */
export const QUESTIONS = [
  {
    id: "q-00000000a2",
    text: "What have you read lately that you liked?",
    kind: "long_text",
    options: [],
    form_options: [],
    asked: [
      ask("Globex", "Software Engineer", 9),
      ask("Globex", "Platform Engineer", 10),
      ask("Initech", "Software Engineer", 11),
    ],
  },
  {
    id: "q-00000000a1",
    text: "Are you interviewing anywhere else?",
    kind: "yes_no",
    options: [],
    form_options: [],
    asked: [ask("Northwind", "Software Engineer", 12)],
  },
  {
    id: "q-00000000a3",
    text: "How did you hear about Fabrikam?",
    kind: "choice",
    options: ["Trade fair", "Referral", "Job board"],
    form_options: [],
    asked: [ask("Fabrikam", "Data Developer", 13)],
  },
  {
    id: "q-00000000a4",
    text: "When is the earliest you could start?",
    kind: "date",
    options: [],
    form_options: [],
    asked: [ask("Contoso", "Software Engineer", 14)],
  },
  {
    id: "q-00000000a5",
    text: "Referred by",
    kind: "text",
    options: [],
    form_options: ["Employee referral", "Recruiter", "Other"],
    asked: [ask("Litware", "Backend Engineer", 15)],
  },
  {
    id: "q-00000000a6",
    text: "Describe <b>your</b> ideal team",
    kind: "long_text",
    options: [],
    form_options: [],
    asked: [ask("Acme <i>Labs</i>", "ML Engineer <script>alert(1)</script>", 16)],
  },
];

/** The next planned run: today 14:00, or tomorrow 09:00 once 14:00 has passed. */
function nextRunIso() {
  const run = new Date();
  run.setHours(NEXT_RUN_HOUR, 0, 0, 0);
  if (run.getTime() <= Date.now()) {
    run.setTime(run.getTime() + MS_PER_DAY);
    run.setHours(FALLBACK_HOUR, 0, 0, 0);
  }
  return run.toISOString();
}

const appRef = ({ url, company, title }) => ({ url, company, title });

/**
 * The view for the current answers and skips.
 * @param {Set<string>} skipped Skipped application urls.
 * @param {string} scenario `empty` has nothing; `paused` pauses runs and has one row ready to retry.
 */
export function viewFor(skipped, scenario) {
  if (scenario === "empty") return base([], [], 0, scenario);
  const open = [];
  const waiting = new Map(); // url -> {app, ids} for applications with a question still open
  const ready = new Map(); // url -> app: every question answered
  for (const question of QUESTIONS) {
    const apps = question.asked.filter((app) => !skipped.has(app.url));
    if (answered.has(question.id)) {
      for (const app of apps) if (!waiting.has(app.url)) ready.set(app.url, app);
      continue;
    }
    if (apps.length > 0) open.push({ ...question, asked: apps });
    for (const app of apps) waiting.set(app.url, app);
  }
  for (const url of waiting.keys()) ready.delete(url);
  const retry = [...ready.values()].map(appRef);
  if (scenario === "paused") {
    retry.push({
      url: "https://jobs.example.com/tailspin",
      company: "Tailspin",
      title: "Backend Engineer",
    });
  }
  return base(open, retry, 3, scenario);
}

function base(questions, retry, unregistered, scenario) {
  const paused = scenario === "paused";
  return {
    questions,
    retry,
    skipped: [],
    unregistered,
    answered: answered.size,
    unreadable: 0,
    csv_error: null,
    next_run: paused ? null : nextRunIso(),
    task: "on",
    paused,
  };
}
