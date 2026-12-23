// The mock's question side (m2 D8): asks an agent put to the owner and the
// answer route. Flags:
//   --questions manager,main   which asks start waiting (manager, main, several, long, room), in that order
//   --question-reply answered|stale|refused|down   what POST /api/question/answer does
//     (answered: emits question_resolved, then replies taken, as the race can go;
//      stale: replies answered false; refused: a 400; down: a 502)
// The mock always has an approval waiting, so `--questions room` with `npm run dev`, at
// /mobile.html#k=dev on the Chat tab, shows the two together on the phone.
// Dev-only routes for screenshots: POST /api/mock/question/elsewhere {outcome?}
// resolves the oldest waiting ask as if answered elsewhere, and
// POST /api/mock/question/arrive {name} emits that ask again with a fresh id.
import { MAIN_ID, MANAGER_ID } from "./mock-agents.mjs";

const RESUME_QUESTION = "Which résumé should go with the Northwind application?";
const RESUME = {
  question: RESUME_QUESTION,
  header: "Résumé",
  options: [
    { label: "Base résumé", description: "The one-page version you sent last week" },
    { label: "Data résumé", description: "Leads with the SQL and dashboards work" },
    { label: "Ask me later" },
  ],
  multiSelect: false,
  recommended: "Base résumé",
};
const FOLLOW_UP = {
  question: "Send the follow-up today or tomorrow?",
  header: "Follow-up",
  options: [{ label: "Today" }, { label: "Tomorrow" }],
  multiSelect: false,
  recommended: "Today",
};
const HAND_OFF = {
  question: "Which of today's items should go to managers?",
  header: "Hand off",
  options: [{ label: "Budget merge" }, { label: "Newsletter draft" }, { label: "Week plan" }],
  multiSelect: true,
  recommended: null,
};

// A room agent's question, with the fields the daemon adds (its agent id is in no tree). The zero-width space in
// the second label is drawn spelled out.
const ROOM_ASK = {
  id: "q-0000a005",
  agent: "room-c0de0000",
  asker: "Sam's room agent (K7Q4-MZ2A)",
  room: "c0de0000000000000000000000000001",
  roomName: "Website project",
  ask: "a1".padEnd(64, "0"),
  note: "Answer only, not an approval. Everyone in the room sees your answer.",
  askerId: "K7Q4-MZ2A",
  askerKey: "5b".padEnd(64, "0"),
  fromRoom: true,
  questions: [
    {
      question: "Which test should the agent fix first?",
      header: "Tests",
      options: [{ label: "test_session" }, { label: "test_login\u200B", description: "Flaky" }],
      multiSelect: false,
      recommended: "test_session",
    },
  ],
};

// Each named ask: its id, its asker and its questions.
const ASKS = {
  manager: { id: "q-0000a001", agent: MANAGER_ID, asker: "Job applications", questions: [RESUME] },
  main: { id: "q-0000a002", agent: MAIN_ID, asker: "main", questions: [HAND_OFF] },
  several: {
    id: "q-0000a003",
    agent: MANAGER_ID,
    asker: "Job applications",
    questions: [RESUME, FOLLOW_UP],
  },
  long: {
    id: "q-0000a004",
    agent: "mgr-northwind-long",
    asker: "Northwind data analyst application and the two follow-ups after it",
    questions: [RESUME],
  },
  room: ROOM_ASK,
};

// The asks waiting now, oldest first; answering or resolving removes one.
let waiting = [];
let arrivals = 0;

function askEvent(ask, id = ask.id) {
  return { ...ask, id, route: "console", repo: "Signal", at: new Date().toISOString() };
}

/** Emits the asks `--questions` names (default none). */
export function seedQuestions(emit, args) {
  const names = typeof args.questions === "string" ? args.questions.split(",") : [];
  waiting = names.filter((name) => ASKS[name]).map((name) => askEvent(ASKS[name]));
  waiting.forEach((event) => emit("question", event));
}

/** Resolves `id` on every page and drops it from the waiting list. */
function resolve(emit, id, outcome) {
  const ask = waiting.find((event) => event.id === id);
  waiting = waiting.filter((event) => event.id !== id);
  emit("question_resolved", {
    id: `r-${id}-${outcome}`,
    questionId: id,
    agent: ask?.agent ?? MANAGER_ID,
    outcome,
  });
}

/** The answer route. Returns [status, body] for POST /api/question/answer. */
function answer(emit, body, mode) {
  const { id, answers, skipped } = body;
  if (typeof id !== "string" || Boolean(answers) === Boolean(skipped))
    return [400, { error: "send an id and either answers or skipped" }];
  if (mode === "stale") return [200, { answered: false }];
  if (mode === "refused")
    return [400, { error: "\"Pick one\" isn't one of this question's answers" }];
  if (mode === "down") return [502, { error: "The sessions daemon isn't answering." }];
  // Resolved before the reply, as the real daemon's event can beat the POST's answer.
  resolve(emit, id, skipped ? "skipped" : "answered");
  return [200, { answered: true }];
}

/** The question routes; false when the route isn't one of them. */
export async function handleQuestions(req, res, url, { json, readJson, emit, args }) {
  if (req.method !== "POST") return false;
  if (url.pathname === "/api/question/answer") {
    const [status, body] = answer(emit, await readJson(req), args["question-reply"] ?? "answered");
    return (json(res, status, body), true);
  }
  if (url.pathname === "/api/mock/question/elsewhere") {
    const { outcome = "answered" } = await readJson(req);
    if (waiting[0]) resolve(emit, waiting[0].id, outcome);
    return (json(res, 200, { ok: true }), true);
  }
  if (url.pathname === "/api/mock/question/arrive") {
    const { name } = await readJson(req);
    const ask = ASKS[name];
    if (!ask) return (json(res, 400, { error: "no such ask" }), true);
    arrivals += 1;
    const event = askEvent(ask, `q-0000b${String(arrivals).padStart(3, "0")}`);
    waiting.push(event);
    emit("question", event);
    return (json(res, 200, { ok: true }), true);
  }
  return false;
}
