// The mock's Needs you routes (m2-needs-you; shapes: tools/console/src/signal_console/server/
// routes/needs_you). Held in memory until the mock restarts. Flag: --needs-you <scenario>
//   default   seven waits   empty   none   many   fourteen ("Show 6 more")
//   error     GET answers 502 "the brief's state couldn't be read"
//   slow      every POST waits 1.5 s (the buttons read `Working…`)
//   kept      every answer comes back daemon_down (kept in the brief as H31)
//   jobhunt   two jobhunt question waits (W28 yes/no, W29 long text, each with Decline); answering
//             one replies `applied` and removes it from the Job hunt page too (jobhunt-link.mjs)
import { MAIN_ID, MANAGER_ID } from "../mock-agents.mjs";
import { answered, markAnswered } from "./jobhunt-link.mjs";
import { startItems, tomorrowMorning } from "./needs-you-data.mjs";

const SLOW_MS = 1500;
const HOUR_MS = 3_600_000;
const OP = "op-0000beef";
const BASE = "/api/needs-you";

const DECLINE = "Decline to answer";
const MAX_LONG = 1000;
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** The answer's refusal in the server's words, or null when it fits the ask. */
function refusal(entry, value) {
  const ask = entry.ask;
  if (!ask) return `${entry.ref} doesn't take an answer; mark it done instead`;
  const word = String(value).trim().toLowerCase();
  if (ask.decline && String(value).trim() === DECLINE) return null;
  if (ask.type === "long_text" && String(value).length > MAX_LONG)
    return "answer in 1000 characters or fewer";
  if (ask.type === "yes_no" && !["yes", "no"].includes(word)) return "answer yes or no";
  if (ask.type === "choice" && !ask.options.includes(value))
    return `pick one of: ${ask.options.join(", ")}`;
  if (ask.type === "done" && value !== "done") return "answer done";
  return null;
}

/** How an answer was delivered: a logger in the mock's tree gets it, any other keeps it. */
function delivery(entry, scenario) {
  if (entry.qid) return { outcome: "applied", note_ref: null };
  if (scenario === "kept") return { outcome: "daemon_down", note_ref: "H31" };
  if (!entry.logger) return { outcome: "no_agent", note_ref: "H32" };
  if ([MAIN_ID, MANAGER_ID].includes(entry.logger))
    return { outcome: "sent", queued: entry.logger === MAIN_ID, note_ref: null };
  return { outcome: "agent_gone", note_ref: "H31" };
}

/** @returns a handler `(req, res, url, {json, readJson}) => Promise<boolean>`. */
export function makeNeedsYouHandler(args) {
  const scenario = typeof args["needs-you"] === "string" ? args["needs-you"] : "default";
  let items = startItems(scenario);
  let removed = [];
  const snoozed = scenario === "empty" ? 0 : 1;

  // A jobhunt wait answered on the Job hunt page is gone from here too.
  const awake = () => items.filter((entry) => !entry.qid || !answered.has(entry.qid));
  const view = () => ({
    items: awake(),
    count: awake().length,
    more: 0,
    snoozed: { count: snoozed, next_until: snoozed ? tomorrowMorning() : null },
  });
  const take = (refs) => {
    removed = items.filter((entry) => refs.includes(entry.ref));
    items = items.filter((entry) => !refs.includes(entry.ref));
    return removed.map((entry) => entry.ref);
  };

  function answer(body) {
    const entry = items.find((candidate) => candidate.ref === body.ref);
    if (!entry) return [400, { error: `${body.ref} is already closed` }];
    const refused = refusal(entry, body.value);
    if (refused) return [400, { error: refused }];
    take([entry.ref]);
    if (entry.qid) markAnswered(entry.qid);
    const reply = { ref: entry.ref, agent: entry.logger || null, queued: false };
    return [200, { ...reply, ...delivery(entry, scenario) }];
  }

  function undo() {
    const back = removed.map((entry) => entry.ref);
    items = [...items, ...removed].sort((a, b) => a.seq - b.seq);
    removed = [];
    return [200, { changed: back }];
  }

  async function post(path, body) {
    if (scenario === "slow") await wait(SLOW_MS);
    const refs = Array.isArray(body.refs) ? body.refs : [];
    if (path === "/answer") return answer(body);
    if (path === "/done") return [200, { op: OP, changed: take(refs), skipped: [] }];
    if (path === "/snooze") {
      const until = new Date(Date.now() + HOUR_MS).toISOString();
      return [200, { op: OP, until, changed: take(refs), skipped: [] }];
    }
    return path === "/undo" ? undo() : null;
  }

  return async (req, res, url, { json, readJson }) => {
    if (!url.pathname.startsWith(BASE)) return false;
    const path = url.pathname.slice(BASE.length);
    if (req.method === "GET" && path === "") {
      if (scenario === "error")
        return (json(res, 502, { error: "the brief's state couldn't be read" }), true);
      return (json(res, 200, view()), true);
    }
    if (req.method !== "POST") return false;
    const reply = await post(path, await readJson(req));
    if (!reply) return false;
    return (json(res, reply[0], reply[1]), true);
  };
}
