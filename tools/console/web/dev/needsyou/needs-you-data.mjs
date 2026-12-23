// The mock's canned Needs you waits (Home's list, m2-needs-you): seven in the default scenario,
// an empty one, and fourteen for the "Show N more" state. Items use the server's snake_case shape.
import { MAIN_ID, MANAGER_ID } from "../mock-agents.mjs";

const MINUTE = 60_000;
const ago = (minutes) => new Date(Date.now() - minutes * MINUTE).toISOString();

const item = (seq, ref, minutes, fields) => ({
  seq,
  ref,
  at: ago(minutes),
  kind: "waiting",
  title: "",
  detail: "",
  priority: "normal",
  untrusted: false,
  source: "session",
  has_undo: false,
  ask: null,
  logger: "",
  ...fields,
});

/** A logger id that is not in the mock's agent tree (its agent is gone). */
export const GONE_ID = "mgr-gone";

const SEVEN = [
  item(21, "W21", 12, {
    title: "Send the cover letter to Acme?",
    priority: "high",
    ask: { type: "yes_no" },
    logger: MANAGER_ID,
  }),
  item(22, "W22", 30, {
    title: "Which résumé goes with the Northwind application?",
    ask: { type: "choice", options: ["Base résumé", "Data résumé", "Hold"] },
    logger: MAIN_ID,
  }),
  item(23, "W23", 45, {
    title: "Which of today's items should go to managers?",
    ask: {
      type: "choice",
      options: [
        "Budget merge",
        "Newsletter draft",
        "Week plan",
        "Cover letters",
        "Inbox sweep",
        "None",
      ],
    },
    logger: MAIN_ID,
  }),
  item(24, "W24", 120, {
    title: "What should the follow-up to Robin say?",
    detail:
      "Robin asked for the revised model. The first line of the draft is still open.\nSay what to open with.",
    ask: { type: "text" },
    logger: GONE_ID,
  }),
  item(25, "W25", 200, {
    title: "Print the lease and sign it",
    ask: { type: "done" },
    source: "jobhunt",
  }),
  item(26, "W26", 400, { title: "Look at the budget totals", source: "session" }),
  item(27, "W27", 600, {
    title: "Reply to <b>Dana</b>?",
    ask: { type: "yes_no" },
    untrusted: true,
    source: "mail-digest",
  }),
];

const EXTRA = Array.from({ length: 7 }, (_, n) =>
  item(30 + n, `W${30 + n}`, 700 + n * 30, { title: `Check item ${n + 1} in the weekly plan` }),
);

/** Two jobhunt question waits (scenario `jobhunt`); `qid` is mock-only, linking each to the page's question. */
const JOBHUNT = [
  item(28, "W28", 8, {
    title: 'Job form question: "Are you interviewing anywhere else?"',
    detail:
      "Asked by Northwind (Software Engineer). Answer here or on the Job hunt page; jobhunt saves it to profile.md and retries those applications on its next run. Skipping one application is on the Job hunt page.",
    ask: { type: "yes_no", decline: true },
    untrusted: true,
    source: "jobhunt",
    qid: "q-00000000a1",
  }),
  item(29, "W29", 9, {
    title: 'Job form question: "What have you read lately that you liked?"',
    detail:
      "Asked by Globex (Software Engineer), Globex (Platform Engineer) and Initech (Software Engineer). Answer here or on the Job hunt page; jobhunt saves it to profile.md and retries those applications on its next run.",
    ask: { type: "long_text", decline: true },
    untrusted: true,
    source: "jobhunt",
    qid: "q-00000000a2",
  }),
];

/** The waits a scenario starts with. */
export function startItems(scenario) {
  if (scenario === "jobhunt") return [...JOBHUNT];
  if (scenario === "empty") return [];
  if (scenario === "many") return [...SEVEN, ...EXTRA];
  return [...SEVEN];
}

/** Tomorrow 08:00 local, as the snoozed words' "back at". */
export function tomorrowMorning() {
  const at = new Date();
  at.setDate(at.getDate() + 1);
  at.setHours(8, 0, 0, 0);
  return at.toISOString();
}
