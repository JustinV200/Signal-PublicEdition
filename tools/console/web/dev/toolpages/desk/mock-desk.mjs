// The mock's desk tool page routes (plan m2-u08, section 5.8): GET /api/tools/<tool>/page,
// POST settings, check and chat, and the pages' actions (trading-desk/pause, keyforge/open,
// jobhunt/run and jobhunt/stop, vault/add, edit, password and remove) and the Browser rules routes (mock-browser-rules.mjs), with canned data (desk-*.mjs). It answers trading-desk,
// keyforge, jobhunt, browser and vault (browser has no actions of its own; vault's four open the vault's window). It returns false for
// every other path, and it must be asked before u06's handler (mock-toolpages.mjs), which
// answers 404 for a tool that isn't its own.
// Scenario flags (all optional, set when starting the mock):
//   --desk-trading normal|usage-out|down|empty|config-error
//        down: the daemon is stopped (books from the config, Pause refused with 502)
//   --desk-keyforge normal|missing|empty|config-error
//   --desk-jobhunt normal|going|failed|no-task|task-off|empty|csv-error
//        Run now waits 1.5 s then the run is going; Stop run ends it as stopped by you
//        --jobhunt-questions default|empty|conflict|error|slow|paused|unavailable: the needs-info
//        questions (jobhunt-questions/mock-jobhunt-questions.mjs; shares answers with --needs-you jobhunt)
//        Run settings and notes (mock-jobhunt-settings.mjs): normal shows set times; also
//        settings-every|settings-paused|settings-close|settings-unreadable|settings-config-error|
//        settings-unavailable|settings-error|settings-refuse (see desk-jobhunt-settings.mjs)
//   --desk-browser normal|allow-all|no-sites|problem|empty|pending
//        pending: browser.toml adds example.org and drops send, which aren't allowed yet
//   --browser-dialog allow|deny|timeout   how the desktop dialog answers a rules save that lets
//        the browser do more (2 s delay; stricter saves need no dialog): see mock-browser-rules.mjs
//   --desk-vault normal|empty|no-vault|malformed
//   --desk-vault-dialog saved|cancelled|timed-out|denied|locked|busy   how the vault window ends
//        for Add login, Edit, Change password and Remove (desk-vault-actions.mjs; --desk-vault-ms
//        sets how long it stays open)
//   --page-state normal|empty|error|stale|loading and --page-health active|down|off|not-set-up
//        apply as in mock-toolpages.mjs (empty also empties the activity log)
import { DESK_CHOICES } from "./desk-choices.mjs";
import { deskSettings, deskStatusData, DESK_REGISTRY } from "./desk-status.mjs";
import {
  browserActivity,
  browserAdvanced,
  browserCheck,
  browserView,
  PROBLEM,
  SITES,
} from "./desk-browser.mjs";
import { makeBrowserRules } from "./mock-browser-rules.mjs";
import { makeJobhuntSettings } from "./mock-jobhunt-settings.mjs";
import { makeJobhuntQuestions } from "./jobhunt-questions/mock-jobhunt-questions.mjs";
import { jobhuntActivity, jobhuntAdvanced, jobhuntView } from "./desk-jobhunt.mjs";
import { keyforgeActivity, keyforgeAdvanced, keyforgeView } from "./desk-keyforge.mjs";
import { startBooks, tradingActivity, tradingAdvanced, tradingView } from "./desk-trading.mjs";
import { makeVaultActions } from "./desk-vault-actions.mjs";
import {
  vaultActivity,
  vaultAdvanced,
  vaultFailure,
  vaultLogins,
  vaultView,
} from "./desk-vault.mjs";

const PAGE_SIZE = 20;
const PART_NAMES = ["status", "settings", "activity", "view", "advanced"];
const HANG_MS = 60_000;
const ACTION_MS = 800;
const RUN_START_MS = 1500;
const TOOL_PATH =
  /^\/api\/tools\/([a-z0-9-]+)\/(page|settings|check|chat|pause|open|run|stop|choices|add|edit|password|remove)$/;
const CONFIG_ERROR = {
  "trading-desk": [
    "config error",
    "config.toml: [[books]] 2 has no name. Fix tools/trading-desk/config.toml, then check again.",
  ],
  keyforge: [
    "keyforge.toml: unknown key(s) ['models']",
    "Fix tools/keyforge/.state/keyforge.toml (see keyforge.example.toml), then check again.",
  ],
};

const failed = (error, fix, command) => ({
  ok: false,
  error,
  ...(fix ? { fix } : {}),
  ...(command ? { command } : {}),
});

/** The handler for the desk routes, started from the mock's `args`. */
export function makeDeskHandler(args) {
  const pageState = typeof args["page-state"] === "string" ? args["page-state"] : "normal";
  const health = typeof args["page-health"] === "string" ? args["page-health"] : "active";
  const scenario = {
    "trading-desk": String(args["desk-trading"] ?? "normal"),
    keyforge: String(args["desk-keyforge"] ?? "normal"),
    jobhunt: String(args["desk-jobhunt"] ?? "normal"),
    browser: String(args["desk-browser"] ?? "normal"),
    vault: String(args["desk-vault"] ?? "normal"),
  };
  if (pageState === "empty") {
    for (const tool of Object.keys(scenario)) scenario[tool] = "empty";
  }
  const books = startBooks();
  const settings = Object.fromEntries(Object.keys(DESK_REGISTRY).map((t) => [t, deskSettings(t)]));
  const seeds = {
    "trading-desk": tradingActivity(),
    keyforge: keyforgeActivity(),
    jobhunt: jobhuntActivity(),
    browser: browserActivity(),
    vault: vaultActivity(),
  };
  const activity = Object.fromEntries(
    Object.entries(seeds).map(([tool, rows]) => [tool, pageState === "empty" ? [] : rows]),
  );
  const browserRules = makeBrowserRules({
    scenario: scenario.browser,
    sites: SITES,
    problem: PROBLEM,
    dialog: typeof args["browser-dialog"] === "string" ? args["browser-dialog"] : "allow",
    record: (kind, text) => record("browser", kind, text),
  });
  const vaultLoginsState = vaultLogins(scenario.vault);
  const vaultActions = makeVaultActions(args, vaultLoginsState, (...row) =>
    record("vault", ...row),
  );
  const jobhuntSettings = makeJobhuntSettings({
    getScenario: () => scenario.jobhunt,
    record: (kind, text) => record("jobhunt", kind, text),
  });
  const jobhuntQuestions = makeJobhuntQuestions({
    getScenario: () => String(args["jobhunt-questions"] ?? "default"),
    record: (kind, text) => record("jobhunt", kind, text),
  });
  const viewReads = {};
  let checkedAt = Date.now();

  const record = (tool, kind, text) =>
    activity[tool].unshift({ at: new Date().toISOString(), kind, text });

  function view(tool) {
    const reads = (viewReads[tool] = (viewReads[tool] ?? 0) + 1);
    if (pageState === "error" || (pageState === "stale" && reads > 1)) {
      return failed("the tool didn't answer", "Check again when it has.");
    }
    const down = tool === "vault" ? vaultFailure(scenario.vault) : null;
    if (down) return failed(...down);
    const data = {
      browser: () => browserView(scenario[tool], browserRules),
      vault: () => vaultView(scenario[tool], vaultLoginsState),
      keyforge: () => keyforgeView(scenario[tool]),
      jobhunt: () => jobhuntView(scenario[tool]),
      "trading-desk": () => tradingView(scenario[tool], books),
    }[tool]();
    return data ? { ok: true, data } : failed(...CONFIG_ERROR[tool]);
  }

  function advanced(tool) {
    const down = tool === "vault" ? vaultFailure(scenario.vault) : null;
    if (down) return failed(...down);
    const data = {
      browser: browserAdvanced,
      vault: vaultAdvanced,
      keyforge: keyforgeAdvanced,
      jobhunt: jobhuntAdvanced,
      "trading-desk": tradingAdvanced,
    };
    return { ok: true, data: data[tool]() };
  }

  function activityPart(tool, before) {
    const older = before ? activity[tool].filter((r) => r.at < before) : activity[tool];
    return { ok: true, data: { rows: older.slice(0, PAGE_SIZE), more: older.length > PAGE_SIZE } };
  }

  function page(res, tool, query, json) {
    let parts = (query.get("parts") ?? PART_NAMES.join(",")).split(",");
    if (parts.some((p) => !PART_NAMES.includes(p))) return json(res, 400, { error: "bad parts" });
    // Loading: the view never arrives, so a page waits on it with the rest in hand.
    if (pageState === "loading") parts = parts.filter((p) => p !== "view");
    if (parts.length === 0)
      return void setTimeout(() => json(res, 504, { error: "slow" }), HANG_MS);
    const readers = {
      status: () => ({ ok: true, data: deskStatusData(tool, scenario[tool], health, checkedAt) }),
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
        target.value = target.type === "int" ? Number(text) : text;
        result.set.push(id);
        record(tool, "saved", `Settings: ${id} → ${String(text).slice(0, 60)}`);
      }
    }
    json(res, 200, result);
  }

  function chat(res, tool, body, { json, emit, newId }) {
    if (typeof body.text !== "string" || !body.text.trim())
      return json(res, 400, { error: "text required" });
    const id = newId("m");
    emit("message", {
      id,
      role: "you",
      kind: "chat",
      at: new Date().toISOString(),
      text: body.text,
    });
    json(res, 202, { id });
    record(tool, "sent", `"${body.text.slice(0, 120)}"`);
    setTimeout(() => emit("delivery", { id: newId("d"), messageId: id, status: "sent" }), 300);
  }

  function pause(res, body, json) {
    if (typeof body.paused !== "boolean")
      return json(res, 400, { error: "paused must be true or false" });
    if (scenario["trading-desk"] === "down")
      return json(res, 502, { error: "the trading-desk daemon isn't running: start it first" });
    const word = body.paused ? "paused" : "resumed";
    const hit = books.filter((b) => (body.book === null || b.name === body.book) && !b.halted);
    for (const book of hit) book.paused = body.paused;
    record(
      "trading-desk",
      word,
      body.book ? `${body.book} ${word} from this page` : `every book ${word} from this page`,
    );
    setTimeout(() => json(res, 200, { ok: true }), ACTION_MS);
  }

  function open(res, json) {
    if (scenario.keyforge === "missing")
      return json(res, 409, { error: "put the model files in place first" });
    record("keyforge", "opened", "window opened from this page");
    json(res, 200, { ok: true });
  }

  function runJob(res, json) {
    const refusals = {
      "no-task": "no scheduled task: register it with Run setup again",
      "task-off": "the task is off: turn it on in Settings > Tools",
      going: "a run is going",
    };
    const why = refusals[scenario.jobhunt];
    if (why) return json(res, 409, { error: why });
    setTimeout(() => {
      scenario.jobhunt = "going";
      record("jobhunt", "run", "run started from this page");
      json(res, 200, { ok: true, log: "2026-12-15-140001.log" });
    }, RUN_START_MS);
  }

  function stopJob(res, json) {
    if (scenario.jobhunt !== "going") return json(res, 409, { error: "no run is going" });
    scenario.jobhunt = "stopped";
    record("jobhunt", "run", "run stopped from this page");
    json(res, 200, { ok: true });
  }

  return async function handleDesk(req, res, url, { json, readJson, emit, newId }) {
    if (
      await browserRules.handle(req, res, url, { json, readJson }, browserCheck(scenario.browser))
    )
      return true;
    if (await jobhuntSettings.handle(req, res, url, { json, readJson })) return true;
    if (await jobhuntQuestions.handle(req, res, url, { json, readJson })) return true;
    const match = TOOL_PATH.exec(url.pathname);
    if (!match || !(match[1] in DESK_REGISTRY)) return false;
    const [, tool, verb] = match;
    if (verb === "page" && req.method === "GET")
      return (page(res, tool, url.searchParams, json), true);
    if (verb === "choices" && req.method === "GET") {
      const list = DESK_CHOICES[`${tool}/${url.searchParams.get("source")}`];
      json(res, list ? 200 : 404, list ? { ok: true, data: list } : { error: "no such list" });
      return true;
    }
    if (req.method !== "POST") return false;
    const body = await readJson(req);
    if (tool === "vault" && ["add", "edit", "password", "remove"].includes(verb))
      return vaultActions(verb, body, res, json);
    if (verb === "settings") save(res, tool, body, json);
    else if (verb === "chat") chat(res, tool, body, { json, emit, newId });
    else if (verb === "check") {
      checkedAt = Date.now();
      record(tool, "setup", "Check again");
      json(res, 200, { ok: true, data: deskStatusData(tool, scenario[tool], health, checkedAt) });
    } else if (verb === "pause" && tool === "trading-desk") pause(res, body, json);
    else if (verb === "open" && tool === "keyforge") open(res, json);
    else if (verb === "run" && tool === "jobhunt") runJob(res, json);
    else if (verb === "stop" && tool === "jobhunt") stopJob(res, json);
    else return false;
    return true;
  };
}
