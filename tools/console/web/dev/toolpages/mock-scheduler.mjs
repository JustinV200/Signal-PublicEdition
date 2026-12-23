// The mock's Scheduler page routes (plan m2-u11): GET /api/tools/scheduler/page, POST
// settings, check and chat, and every /api/scheduler/* route Part B reads or writes (history,
// pause, resume, delete, run, waits, wait/cancel) and, in mock-scheduler-sources.mjs, wait/edit,
// tool-action, tool-set, setup-task and setup-task/set; the form's preview, save and test-run
// (mock-scheduler-form.mjs), and the allowed commands (mock-scheduler-commands.mjs), over in-memory state seeded by
// scheduler-data.mjs. Pause flips, delete removes, Run now queues a request and 3 s later adds a
// result, Cancel removes the wait and its row. Scenario flags (all optional):
//   --sched-state normal|empty|loading|down|no-token|listfail|srcfail|stale
//        down: the daemon isn't running (writes off, rows kept); no-token: it runs without a
//        write token (writes off); listfail: `scheduler list` fails (one error row, the other
//        sources stay); srcfail: trading-desk can't be read (one error row, `Not updating`);
//        stale: the first view read works and later ones fail; loading: the view never arrives;
//        empty: nothing scheduled
//   --sched-approval approved|not_approved|changed   the allowed commands' state (not_approved
//        and changed block the tool-command schedules)
//   --sched-dialog allow|deny|timeout   how the desktop dialog answers a Save list or Approve
//        (see mock-scheduler-commands.mjs)
//   --sched-refuse tool|setup|wait   that source's writes (Remove, Edit, Pause, Set up again, wait
//        edit) answer 502 with words, so the page's refusal shows
//   --sched-mail fail   GET /api/scheduler/mail-accounts answers 502 `not signed in` (the form's
//        Account falls back to a text box); otherwise two accounts, after 300 ms
import { emitMainBusy } from "../mock-agents.mjs";
import { advancedData, makeCommandsRoute, seedCommands } from "./mock-scheduler-commands.mjs";
import { makeFormRoutes } from "./mock-scheduler-form.mjs";
import { makeSourceRoutes } from "./mock-scheduler-sources.mjs";
import { seedActivity, seedSetup, seedTools, statusData } from "./scheduler-data.mjs";
import { seedHistory } from "./scheduler-history.mjs";
import { roomHistory, roomItems } from "./scheduler/room-items.mjs";
import { seedItems, seedWaits } from "./scheduler-items.mjs";
import { at } from "./scheduler-time.mjs";
import { schedulerModelRows } from "./model-rows.mjs";
import { buildView } from "./scheduler-view.mjs";

const PART_NAMES = ["status", "settings", "activity", "view", "advanced"];
const PAGE_SIZE = 20;
const REPLY_DELAY_MS = 1500;
const RUN_RESULT_DELAY_MS = 3000;
const HANG_MS = 60_000;
const MAIL_ACCOUNTS_DELAY_MS = 300;
const MAIL_ACCOUNTS = [
  { alias: "personal", email: "alex@example.com" },
  { alias: "work", email: "alex@work.example.com" },
];
const REPOS = [
  { name: "Signal", path: "C:\\code\\Signal" },
  { name: "webshop", path: "C:\\code\\webshop" },
];
const DEFAULT_HISTORY_LIMIT = 20;
const PAGE_PATH = /^\/api\/tools\/scheduler\/(page|settings|check|chat)$/;
const API_PATH =
  /^\/api\/scheduler\/(history|pause|resume|delete|run|waits|wait\/cancel|wait\/edit|tool-action|tool-set|setup-task|setup-task\/set|preview|save|test-run|commands|mail-accounts|repos)$/;
const DAEMON_CMD = "uv run --project tools/scheduler --frozen --no-sync scheduler daemon";
const MAIN = { kind: "agent", id: "main-0001", name: "Main" };

const CHECKS = {
  ok: (st) => ({
    ok: true,
    words: `daemon running · ${st.items.filter((i) => !i.paused).length} schedules, next 08:00`,
    fix: null,
    command: null,
  }),
  down: () => ({
    ok: false,
    words: "installed, daemon not running",
    fix: "Start it with setup, or run it in a terminal.",
    command: DAEMON_CMD,
  }),
  "no-token": () => ({
    ok: false,
    words: "daemon running, but writes are off: it has no write token",
    fix: "Restart the scheduler daemon.",
    command: DAEMON_CMD,
  }),
};
const failed = (error) => ({ ok: false, error });

/** The handler for the Scheduler's routes, started from the mock's `args`. */
export function makeSchedulerHandler(args) {
  const scenario = typeof args["sched-state"] === "string" ? args["sched-state"] : "normal";
  const approval = typeof args["sched-approval"] === "string" ? args["sched-approval"] : "approved";
  const st = {
    items: [...seedItems(), ...roomItems()],
    waits: seedWaits(),
    tools: seedTools(),
    setup: seedSetup(),
    history: { ...seedHistory(), ...roomHistory() },
  };
  const activity = seedActivity();
  const cmds = seedCommands(approval);
  const dialog = typeof args["sched-dialog"] === "string" ? args["sched-dialog"] : "allow";
  const isMailFailing = args["sched-mail"] === "fail";
  const checkKind = scenario === "down" || scenario === "no-token" ? scenario : "ok";
  let viewReads = 0;
  let checkedAt = Date.now();

  const check = () => CHECKS[checkKind](st);
  const record = (kind, text) =>
    activity.unshift({ at: at(0, new Date().getHours(), new Date().getMinutes()), kind, text });
  const itemOf = (id) => st.items.find((item) => item.id === id);
  const nowIso = () => at(0, new Date().getHours(), new Date().getMinutes());

  function view() {
    viewReads += 1;
    if (scenario === "stale" && viewReads > 1) return failed("timed out after 8 s");
    return {
      ok: true,
      data: buildView(st, {
        scenario,
        approval: cmds.state,
        commands: cmds.list,
        check: check(),
      }),
    };
  }

  function activityPart(before) {
    const older = before ? activity.filter((row) => row.at < before) : activity;
    return { ok: true, data: { rows: older.slice(0, PAGE_SIZE), more: older.length > PAGE_SIZE } };
  }

  function page(res, query, json) {
    let parts = (query.get("parts") ?? PART_NAMES.join(",")).split(",");
    if (parts.some((p) => !PART_NAMES.includes(p))) return json(res, 400, { error: "bad parts" });
    if (scenario === "loading") parts = parts.filter((p) => p !== "view");
    if (parts.length === 0)
      return void setTimeout(() => json(res, 504, { error: "slow" }), HANG_MS);
    const readers = {
      status: () => ({ ok: true, data: statusData(check(), checkedAt) }),
      settings: () => ({ ok: true, data: schedulerModelRows() }),
      activity: () => activityPart(query.get("before")),
      view,
      advanced: () => ({ ok: true, data: advancedData(cmds, st.items) }),
    };
    json(res, 200, {
      tool: "scheduler",
      ...Object.fromEntries(parts.map((p) => [p, readers[p]()])),
    });
  }

  function chat(res, body, { json, emit, newId }) {
    const text = body.text;
    if (typeof text !== "string" || !text.trim()) return json(res, 400, { error: "text required" });
    const id = newId("m");
    emit("message", { id, role: "you", kind: "chat", at: new Date().toISOString(), text });
    json(res, 202, { id });
    record("sent", `"${text.slice(0, 120)}"`);
    setTimeout(() => emit("delivery", { id: newId("d"), messageId: id, status: "sent" }), 300);
    setTimeout(() => {
      emit("message", {
        id: newId("m"),
        role: "claude",
        kind: "chat",
        at: new Date().toISOString(),
        text: `About **Scheduler**: you asked "${text}".\n\nThat looks fine from here.`,
      });
      record("reply", "Main answered (open in Home)");
      emitMainBusy(emit, false);
    }, REPLY_DELAY_MS);
  }

  /** Records a finished run on `item` and its history, as the daemon would. */
  function finishRun(item) {
    const last = {
      at: nowIso(),
      result: "ran",
      reason: "sent to Main (Run now from the page)",
      link: MAIN,
    };
    item.last_run = last;
    (st.history[item.id] ??= []).push({ ...last, trigger: item.trigger_words });
    record("ran", `${item.name || item.trigger_words}: ${last.reason}`);
  }

  function writeItem(res, verb, body, json) {
    if (checkKind !== "ok")
      return json(res, 200, { ok: false, error: `Refused: ${check().words}.` });
    const item = itemOf(body.id);
    if (!item) return json(res, 200, { ok: false, error: `No schedule with the id ${body.id}.` });
    const label = item.name || item.trigger_words;
    if (verb === "pause" || verb === "resume") {
      item.paused = verb === "pause";
      record(verb === "pause" ? "paused" : "resumed", label);
    } else if (verb === "delete") {
      st.items.splice(st.items.indexOf(item), 1);
      record("deleted", label);
    } else {
      record("run now", `${label} queued`);
      setTimeout(() => finishRun(item), RUN_RESULT_DELAY_MS);
      return json(res, 200, {
        ok: true,
        request: { request_id: `r-${newHex()}`, queued_at: nowIso() },
      });
    }
    json(res, 200, { ok: true, item: { id: item.id, name: item.name } });
  }

  function cancelWait(res, body, json) {
    const wait = st.waits.find((w) => w.id === body.id);
    if (!wait) return json(res, 502, { error: `no wait ${body.id}` });
    st.waits.splice(st.waits.indexOf(wait), 1);
    const item = itemOf(wait.item_id);
    if (item) st.items.splice(st.items.indexOf(item), 1);
    record("cancelled", `wait: ${wait.what} (${wait.agent})`);
    json(res, 200, { ok: true, wait });
  }

  function history(res, query, json) {
    const limit = Number(query.get("limit") ?? DEFAULT_HISTORY_LIMIT);
    const runs = st.history[query.get("item")] ?? [];
    json(res, 200, {
      ok: true,
      runs: runs.slice(-limit).map((run) => ({ ...run, item_id: query.get("item") })),
    });
  }

  const form = makeFormRoutes(st, {
    checkOk: () => checkKind === "ok",
    check,
    record,
    nowIso,
  });

  const sources = makeSourceRoutes(st, {
    record,
    refuse: typeof args["sched-refuse"] === "string" ? args["sched-refuse"] : null,
  });
  const postCommands = makeCommandsRoute(cmds, { dialog, record });

  return async function handleScheduler(req, res, url, { json, readJson, emit, newId }) {
    const pageMatch = PAGE_PATH.exec(url.pathname);
    const apiMatch = API_PATH.exec(url.pathname);
    if (!pageMatch && !apiMatch) return false;
    const verb = (pageMatch ?? apiMatch)[1];
    if (req.method === "GET") {
      if (verb === "page") page(res, url.searchParams, json);
      else if (verb === "history") history(res, url.searchParams, json);
      else if (verb === "waits") json(res, 200, { waits: st.waits });
      else if (verb === "commands") json(res, 200, advancedData(cmds, st.items));
      else if (verb === "mail-accounts")
        setTimeout(
          () =>
            isMailFailing
              ? json(res, 502, { error: "not signed in" })
              : json(res, 200, { accounts: MAIL_ACCOUNTS }),
          MAIL_ACCOUNTS_DELAY_MS,
        );
      else if (verb === "repos") json(res, 200, { repos: REPOS });
      else return false;
      return true;
    }
    if (req.method !== "POST") return false;
    const body = await readJson(req);
    if (verb === "settings")
      json(res, 200, { set: [], errors: {}, reruns: {}, placeholders_left: [], messages: [] });
    else if (verb === "chat") chat(res, body, { json, emit, newId });
    else if (verb === "check") {
      checkedAt = Date.now();
      json(res, 200, { ok: true, data: statusData(check(), checkedAt) });
    } else if (verb === "wait/cancel") cancelWait(res, body, json);
    else if (sources[verb]) sources[verb](res, body, json, emit);
    else if (verb === "commands") postCommands(res, body, json);
    else if (form[verb]) json(res, 200, form[verb](body));
    else if (["pause", "resume", "delete", "run"].includes(verb)) writeItem(res, verb, body, json);
    else return false;
    return true;
  };
}

const newHex = () => Math.random().toString(16).slice(2, 14).padEnd(12, "0");
