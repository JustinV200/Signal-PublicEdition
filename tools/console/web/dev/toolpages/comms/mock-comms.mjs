// The mock's comms group tool page routes (plan m2-u07): GET /api/tools/<tool>/page, POST
// settings, check and chat, for mail, calendar, rcs, mail-digest and brief, with canned data
// (data-*.mjs), plus the two actions: POST /api/tools/mail-digest/run and /api/tools/brief/ack. Wired
// in front of toolpages/mock-toolpages.mjs (which answers 404 for a tool it doesn't know), so
// u08 and u09 add their own groups in parallel; the few lines it shares with that handler
// (the failed part, activity paging) are dev-only copies, which a later task may fold.
// Returns false for any other tool, so the other handler still serves its own.
//
// Flags (all optional, set when starting the mock; `--comms-tabs` is in mock-ui.mjs):
//   --page-state normal|empty|error|stale|loading   as toolpages/mock-toolpages.mjs: empty is
//        nothing to list, error the view part failing, stale a first good view then failures,
//        loading a view that never arrives
//   --page-health active|down|not-wired|off|not-set-up   the tool's check row
//   --comms reauth|mail-down|clean|cal-down|cal-slow|phone|unpaired|daemon|nocheck|failed|running|
//           digest-down|away|asleep|brief-error
//        reauth: work needs sign-in      mail-down: the mail view fails (status down too)
//        clean: no skipped calendar      cal-down: Google failed, the cache is shown
//        cal-slow: Google was slow       phone: the phone is unreachable
//        unpaired: pairing expired (status down)    daemon: not syncing (status down)
//        nocheck: rcs couldn't run its check (status down, no fix)
//        failed: the digest's last 2 runs failed    running: the 07:00 run is going
//        digest-down: the digest's state.json is unreadable (status down too)
//        away / asleep: the brief's You line       brief-error: the brief's log is unreadable
//        (`--page-state empty` is "no run yet" for the digest and "caught up" for the brief)
import { emitMainBusy } from "../../mock-agents.mjs";
import { COMMS_TOOLS, seedActivity, statusData, statusRow } from "./comms-data.mjs";
import { MAIL_ACCOUNT_CHOICES, commsSettings } from "./comms-settings.mjs";
import { calendarAdvanced, calendarView } from "./data-calendar.mjs";
import { MAIL_DOWN, mailAdvanced, mailView } from "./data-mail.mjs";
import { BRIEF_ERROR, LATEST, briefAdvanced, briefView } from "./data-brief.mjs";
import { DIGEST_DOWN, digestAdvanced, digestView, digestWords } from "./data-digest.mjs";
import { rcsAdvanced, rcsDown, rcsView, rcsWords } from "./data-rcs.mjs";

const PAGE_SIZE = 20;
const PART_NAMES = ["status", "settings", "activity", "view", "advanced"];
const SAVE_MAX_VALUE_CHARS = 60;
const REPLY_DELAY_MS = 1500;
const HANG_MS = 60_000;
const TOOL_PATH = /^\/api\/tools\/([a-z0-9-]+)\/(page|settings|check|chat|run|ack|choices)$/;
const MAIL_WORDS = "3 accounts saved (not tested against Google)";

const failed = (error, fix, command) => ({
  ok: false,
  error,
  ...(fix ? { fix } : {}),
  ...(command ? { command } : {}),
});

/** The handler for the comms tool page routes, started from the mock's `args`. */
export function makeCommsHandler(args) {
  const pageState = typeof args["page-state"] === "string" ? args["page-state"] : "normal";
  const health = typeof args["page-health"] === "string" ? args["page-health"] : "active";
  const scenario = typeof args.comms === "string" ? args.comms : "normal";
  const isEmpty = pageState === "empty";
  const activity = Object.fromEntries(
    Object.keys(COMMS_TOOLS).map((tool) => [tool, isEmpty ? [] : seedActivity(tool)]),
  );
  const settings = commsSettings();
  const viewReads = {};
  let checkedAt = Date.now();
  // Run now was used (the digest reads running); Got it was used (the bookmark moved).
  let isRunStarted = false;
  let isAcked = false;

  const record = (tool, kind, text) =>
    activity[tool].unshift({ at: new Date().toISOString(), kind, text });

  const words = {
    mail: MAIL_WORDS,
    calendar: "installed",
    rcs: rcsWords(scenario),
    "mail-digest": digestWords(scenario, isEmpty),
    brief: "installed",
  };
  const down = {
    mail: scenario === "mail-down" ? { ...MAIL_DOWN, words: MAIL_DOWN.error } : null,
    calendar: null,
    rcs: rcsDown(scenario),
    "mail-digest":
      scenario === "digest-down" ? { ...DIGEST_DOWN, words: "its state file is unreadable" } : null,
    brief: null,
  };

  const status = (tool) => ({
    ok: true,
    data: statusData(
      tool,
      statusRow(tool, words[tool], down[tool], health),
      checkedAt,
      scenario !== "daemon",
    ),
  });

  function view(tool) {
    const reads = (viewReads[tool] = (viewReads[tool] ?? 0) + 1);
    if (pageState === "error" || (pageState === "stale" && reads > 1)) {
      return failed("the tool didn't answer", "Check again when it has.");
    }
    if (tool === "mail") {
      if (scenario === "mail-down")
        return failed(MAIL_DOWN.error, MAIL_DOWN.fix, MAIL_DOWN.command);
      return { ok: true, data: mailView(scenario, isEmpty) };
    }
    if (tool === "calendar") return { ok: true, data: calendarView(scenario, isEmpty) };
    if (tool === "mail-digest") {
      if (scenario === "digest-down") {
        return failed(DIGEST_DOWN.error, DIGEST_DOWN.fix, DIGEST_DOWN.command);
      }
      return { ok: true, data: digestView(scenario, isEmpty, isRunStarted) };
    }
    if (tool === "brief") {
      if (scenario === "brief-error") return failed(BRIEF_ERROR.error, BRIEF_ERROR.fix);
      return { ok: true, data: briefView(scenario, isEmpty, isAcked) };
    }
    return { ok: true, data: rcsView(scenario, isEmpty) };
  }

  function advanced(tool) {
    if (tool === "mail") return { ok: true, data: mailAdvanced() };
    if (tool === "calendar") return { ok: true, data: calendarAdvanced(scenario) };
    if (tool === "mail-digest") return { ok: true, data: digestAdvanced() };
    if (tool === "brief") return { ok: true, data: briefAdvanced(isAcked) };
    return { ok: true, data: rcsAdvanced() };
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
      status: () => status(tool),
      settings: () => ({ ok: true, data: settings[tool] }),
      activity: () => activityPart(tool, query.get("before")),
      view: () => view(tool),
      advanced: () => advanced(tool),
    };
    json(res, 200, { tool, ...Object.fromEntries(parts.map((p) => [p, readers[p]()])) });
  }

  function save(res, tool, body, json) {
    const result = { set: [], errors: {}, reruns: {}, placeholders_left: [], messages: [] };
    for (const [id, text] of Object.entries(body.values ?? {})) {
      const target = settings[tool].find((r) => r.id === id);
      if (!target) result.errors[id] = "no such setting";
      else {
        target.value = target.type === "bool" ? text === "yes" : text;
        result.set.push(id);
        if (target.type === "int") {
          result.reruns[id] = `Refresh the agenda every ${text} minutes`;
        }
        record(tool, "saved", `Settings: ${id} → ${String(text).slice(0, SAVE_MAX_VALUE_CHARS)}`);
      }
    }
    json(res, 200, result);
  }

  function chat(res, tool, body, { json, emit, newId }) {
    const text = body.text;
    if (typeof text !== "string" || !text.trim()) return json(res, 400, { error: "text required" });
    const id = newId("m");
    emit("message", { id, role: "you", kind: "chat", at: new Date().toISOString(), text });
    json(res, 202, { id });
    record(tool, "sent", `"${text.slice(0, 120)}"`);
    setTimeout(() => emit("delivery", { id: newId("d"), messageId: id, status: "sent" }), 300);
    setTimeout(() => {
      emit("message", {
        id: newId("m"),
        role: "claude",
        kind: "chat",
        at: new Date().toISOString(),
        text: `About **${COMMS_TOOLS[tool]}**: you asked "${text}".\n\nThat looks fine from here.`,
      });
      record(tool, "reply", "Main answered (open in Home)");
      emitMainBusy(emit, false);
    }, REPLY_DELAY_MS);
  }

  /** Run now: starts once (the view then reads running); a second start is refused. */
  function runDigest(res, json) {
    if (isRunStarted || scenario === "running") {
      return json(res, 200, { started: false, words: "a run is already going" });
    }
    isRunStarted = true;
    record("mail-digest", "run", "run started from this page");
    json(res, 200, { started: true });
  }

  /** Got it: the bookmark moves to the newest entry (what the page sent, capped at it). */
  function ackBrief(res, body, json) {
    const through = Number.isInteger(body.through) ? Math.min(body.through, LATEST) : null;
    if (through === null) return json(res, 400, { error: "through must be a whole number" });
    isAcked = true;
    record("brief", "seen", `you marked it seen (through seq ${through})`);
    json(res, 200, { through });
  }

  return async function handleComms(req, res, url, { json, readJson, emit, newId }) {
    const match = TOOL_PATH.exec(url.pathname);
    if (!match || !COMMS_TOOLS[match[1]]) return false;
    const [, tool, verb] = match;
    if (verb === "page" && req.method === "GET")
      return (await page(res, tool, url.searchParams, json), true);
    if (verb === "choices" && req.method === "GET") {
      const isAccounts = tool === "mail" && url.searchParams.get("source") === "accounts";
      json(
        res,
        isAccounts ? 200 : 404,
        isAccounts ? { ok: true, data: MAIL_ACCOUNT_CHOICES } : { error: "no such list" },
      );
      return true;
    }
    if (req.method !== "POST") return false;
    const body = await readJson(req);
    if (verb === "run" && tool === "mail-digest") runDigest(res, json);
    else if (verb === "ack" && tool === "brief") ackBrief(res, body, json);
    else if (verb === "run" || verb === "ack") json(res, 404, { error: "no such route" });
    else if (verb === "settings") save(res, tool, body, json);
    else if (verb === "chat") chat(res, tool, body, { json, emit, newId });
    else {
      checkedAt = Date.now();
      record(tool, "setup", "Check again");
      json(res, 200, status(tool));
    }
    return true;
  };
}
