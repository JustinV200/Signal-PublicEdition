// The mock's tool page routes (plan m2-u06, section 2.1): GET /api/tools/<tool>/page,
// POST settings, check and chat, and the analysis chamber's cancel and run routes,
// for sessions, usage and analysis-chamber, with canned data (toolpages-data.mjs), and the
// hardware pages' (audiohub and whiteboard: mock-hardware.mjs; its devices route is its own).
// Scenario flags (all optional, set when starting the mock):
//   --page-state normal|empty|error|stale|loading
//        empty: nothing to list; error: the view part fails; stale: the first view
//        read works and later ones fail; loading: the view part never arrives
//   --page-health active|down|not-wired|off|not-set-up   the tool's check row
//   --chamber-runs many   the chamber lists 40 more, older runs (every 4th failed)
//   --usage-weekly-missing   the weekly window has no reading
//   --usage-guard go|pause|down   the guard line (default go)
//   --usage-missing   no usage file       --sessions-down   the sessions daemon is down
//   --main-idle       Main starts idle (it starts working by default, so a first send queues)
//   --answer-ms N     the chat reply waits N ms (default 1500)
//   --send-queued     the chat send comes back `queued` and Main is busy
//   --stream-answer   the reply streams word by word before it lands
import {
  emitMainBusy,
  MAIN_ID,
  REPLY_STEP_MS,
  REPLY_STREAM_TEXT,
  streamReply,
} from "../mock-agents.mjs";
import { SCHEDULE_RERUN_TITLE } from "./hardware-data.mjs";
import { makeHardwareMock } from "./mock-hardware.mjs";
import { sessionsModelRows } from "./model-rows.mjs";
import {
  chamberRuns,
  chamberSettings,
  seedActivity,
  sessionsAdvanced,
  sessionsView,
  statusData,
  TOOL_NAMES,
  runStatus,
  usageAdvanced,
  usageView,
} from "./toolpages-data.mjs";

const PAGE_SIZE = 20;
const PART_NAMES = ["status", "settings", "activity", "view", "advanced"];
const SAVE_MAX_VALUE_CHARS = 60;
const REPLY_DELAY_MS = 1500;
const HANG_MS = 60_000;
const TOOL_PATH = /^\/api\/tools\/([a-z0-9-]+)\/(page|settings|check|chat|cancel|run|choices)$/;

const failed = (error, fix, command) => ({
  ok: false,
  error,
  ...(fix ? { fix } : {}),
  ...(command ? { command } : {}),
});

/** The handler for the tool page routes, started from the mock's `args`. */
export function makeToolPagesHandler(args) {
  const pageState = typeof args["page-state"] === "string" ? args["page-state"] : "normal";
  const health = typeof args["page-health"] === "string" ? args["page-health"] : "active";
  const activity = Object.fromEntries(Object.keys(TOOL_NAMES).map((t) => [t, seedActivity(t)]));
  if (pageState === "empty") for (const tool of Object.keys(activity)) activity[tool] = [];
  const hardware = makeHardwareMock(args);
  const settings = {
    "analysis-chamber": chamberSettings(),
    usage: [],
    sessions: sessionsModelRows(),
    ...hardware.settings,
  };
  let runs = pageState === "empty" ? [] : chamberRuns(args["chamber-runs"] === "many");
  const viewReads = {};
  let checkedAt = Date.now();
  let mainStarted = false;

  const record = (tool, kind, text) =>
    activity[tool].unshift({ at: new Date().toISOString(), kind, text });

  function view(tool) {
    if (hardware.isHardware(tool)) return hardware.view(tool);
    const reads = (viewReads[tool] = (viewReads[tool] ?? 0) + 1);
    if (pageState === "error" || (pageState === "stale" && reads > 1)) {
      if (tool === "analysis-chamber") {
        return failed(
          "installed, daemon not running",
          "Start the daemon, then check again.",
          "uv run --project tools/analysis-chamber --frozen --no-sync analysis-chamber serve",
        );
      }
      return failed(
        tool === "usage" ? "usage.json couldn't be read" : "the tool didn't answer",
        "Check again when it has.",
      );
    }
    if (tool === "sessions" && args["sessions-down"]) {
      return failed(
        "the sessions daemon isn't answering",
        "The console restarts it by itself within a second; Check again when it has.",
      );
    }
    if (tool === "usage") {
      const isMissing = Boolean(args["usage-missing"]) || pageState === "empty";
      return {
        ok: true,
        data: usageView({
          isMissing,
          isWeeklyMissing: args["usage-weekly-missing"],
          guard: args["usage-guard"],
        }),
      };
    }
    if (tool === "sessions")
      return { ok: true, data: pageState === "empty" ? { agents: {} } : sessionsView() };
    return { ok: true, data: { runs } };
  }

  function advanced(tool) {
    if (hardware.isHardware(tool)) return hardware.advanced(tool);
    if (tool === "usage") return { ok: true, data: usageAdvanced() };
    if (tool === "sessions") return { ok: true, data: sessionsAdvanced() };
    return { ok: true, data: { log_dir: "C:\\Users\\you\\AppData\\Local\\analysis-chamber" } };
  }

  function activityPart(tool, before) {
    const older = before ? activity[tool].filter((r) => r.at < before) : activity[tool];
    return { ok: true, data: { rows: older.slice(0, PAGE_SIZE), more: older.length > PAGE_SIZE } };
  }

  async function page(res, tool, query, json) {
    let parts = (query.get("parts") ?? PART_NAMES.join(",")).split(",");
    if (parts.some((p) => !PART_NAMES.includes(p))) return json(res, 400, { error: "bad parts" });
    // Loading: the view never arrives, so a page waits on it with the rest in hand.
    if (pageState === "loading") parts = parts.filter((p) => p !== "view");
    if (parts.length === 0)
      return void setTimeout(() => json(res, 504, { error: "slow" }), HANG_MS);
    const readers = {
      status: () => ({ ok: true, data: statusData(tool, health, checkedAt) }),
      settings: () => ({ ok: true, data: settings[tool] ?? [] }),
      activity: () => activityPart(tool, query.get("before")),
      view: () => view(tool),
      advanced: () => advanced(tool),
    };
    json(res, 200, { tool, ...Object.fromEntries(parts.map((p) => [p, readers[p]()])) });
  }

  function save(res, tool, body, json) {
    const values = body.values ?? {};
    const result = { set: [], errors: {}, reruns: {}, placeholders_left: [], messages: [] };
    for (const [id, text] of Object.entries(values)) {
      const target = (settings[tool] ?? []).find((r) => r.id === id);
      if (!target) result.errors[id] = "no such setting";
      else if (id === "max_parallel_runs" && !(Number(text) >= 1 && Number(text) <= 10))
        result.errors[id] = "must be 1-10";
      else if (target.choices && !target.choices.includes(text))
        result.errors[id] = `'${text}' isn't one of: ${target.choices.join(", ")}`;
      else {
        target.value = target.type === "bool" ? text === "yes" : text;
        target.is_placeholder = false;
        result.set.push(id);
        // A setting that re-runs a step (the whiteboard's morning run) says so in its save.
        if (target.rerun) result.reruns[target.rerun] = SCHEDULE_RERUN_TITLE;
        record(tool, "saved", `Settings: ${id} → ${String(text).slice(0, SAVE_MAX_VALUE_CHARS)}`);
      }
    }
    result.placeholders_left = (settings[tool] ?? [])
      .filter((r) => r.is_placeholder)
      .map((r) => r.id);
    json(res, 200, result);
  }

  function chat(res, tool, body, { json, emit, newId }) {
    const text = body.text;
    if (typeof text !== "string" || !text.trim()) return json(res, 400, { error: "text required" });
    const id = newId("m");
    emit("message", { id, role: "you", kind: "chat", at: new Date().toISOString(), text });
    json(res, 202, { id });
    record(tool, "sent", `"${text.slice(0, 120)}"`);
    if (/fail/i.test(text)) {
      setTimeout(
        () =>
          emit("delivery", {
            id: newId("d"),
            messageId: id,
            status: "failed",
            error: "the daemon refused it",
          }),
        300,
      );
      return;
    }
    const status = args["send-queued"] ? "queued" : "sent";
    if (args["send-queued"]) emitMainBusy(emit, true);
    setTimeout(() => emit("delivery", { id: newId("d"), messageId: id, status }), 300);
    replyLater(tool, text, { emit, newId });
  }

  // Main's canned reply after `--answer-ms`; with `--stream-answer` it streams first and the
  // finished message carries the stream's key, so it replaces the streamed text.
  function replyLater(tool, text, { emit, newId }) {
    const stream = { agent: MAIN_ID, messageId: newId("msg"), part: 0 };
    const finish = (extra) => {
      emit("message", {
        id: newId("m"),
        role: "claude",
        kind: "chat",
        at: new Date().toISOString(),
        text: `About **${TOOL_NAMES[tool]}**: you asked "${text}".\n\nThat looks fine from here.`,
        ...extra,
      });
      record(tool, "reply", "Main answered (open in Home)");
      emitMainBusy(emit, false);
    };
    const waitMs = Number(args["answer-ms"] ?? REPLY_DELAY_MS);
    if (!args["stream-answer"]) return void setTimeout(finish, waitMs);
    const words = { ...stream, text: REPLY_STREAM_TEXT, stepMs: REPLY_STEP_MS };
    setTimeout(() => streamReply(emit, words, () => finish(stream)), waitMs);
  }

  return async function handleToolPages(req, res, url, { json, readJson, emit, newId }) {
    if (await hardware.handle(req, res, url, { json, readJson })) return true;
    if (args["main-idle"] && !mainStarted) {
      mainStarted = true;
      emitMainBusy(emit, false);
    }
    const match = TOOL_PATH.exec(url.pathname);
    if (!match) return false;
    const [, tool, verb] = match;
    if (!TOOL_NAMES[tool]) return (json(res, 404, { error: `${tool} has no page` }), true);
    if (verb === "page" && req.method === "GET")
      return (await page(res, tool, url.searchParams, json), true);
    if (verb === "choices" && req.method === "GET") {
      const source = url.searchParams.get("source") ?? "";
      const reply = await hardware.choices(tool, source);
      json(res, reply ? 200 : 404, reply ?? { error: `${tool} has no list called ${source}` });
      return true;
    }
    if (req.method === "GET" && verb === "run" && tool === "analysis-chamber") {
      const found = runs.find((r) => r.run_id === url.searchParams.get("id"));
      return (
        json(res, found ? 200 : 502, found ? runStatus(found) : { error: "no such run" }),
        true
      );
    }
    if (req.method !== "POST") return false;
    const body = await readJson(req);
    if (verb === "settings") save(res, tool, body, json);
    else if (verb === "chat") chat(res, tool, body, { json, emit, newId });
    else if (verb === "check") {
      checkedAt = Date.now();
      record(tool, "setup", "Check again: Active");
      json(res, 200, { ok: true, data: statusData(tool, health, checkedAt) });
    } else if (verb === "cancel" && tool === "analysis-chamber") {
      runs = runs.map((r) => (r.run_id === body.run ? { ...r, status: "cancelled" } : r));
      record(tool, "cancelled", `run ${body.run} cancelled from this page`);
      json(res, 200, { ok: true });
    } else return false;
    return true;
  };
}
