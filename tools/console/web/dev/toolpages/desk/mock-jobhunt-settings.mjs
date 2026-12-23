// The job hunt settings routes for the mock (desk-jobhunt-settings.mjs holds the data): GET and
// POST /api/tools/jobhunt/run-settings, POST notes, notes/remove and attachment. In memory only;
// nothing here touches a real file. The checks are the server's, in short: a bad value answers
// 400 `{error}` in words. The attachment body is read and thrown away (5 MB cap, 413 past it).
//   --desk-jobhunt settings-refuse   every save is refused (400)
//   --desk-jobhunt settings-error    the read fails (502)
//   --desk-jobhunt settings-unavailable   this edition has no settings CLI
import { seedState, showJson, WEEK } from "./desk-jobhunt-settings.mjs";

const MAX_ATTACH_BYTES = 5 * 1024 * 1024;
const SAVE_MS = 700;
const EXTENSIONS = /\.(pdf|docx|md|txt)$/i;
const TIME = /^([01]\d|2[0-3]):[0-5]\d$/;
const NOT_AVAILABLE = "This edition's job runner has no settings CLI yet.";

/** What the CLI would refuse in a saved body, in words, or null. */
function refusal(body, limits) {
  const { schedule: s, run: r } = body;
  const inRange = (n, [low, high]) => Number.isInteger(n) && n >= low && n <= high;
  if (!s || !r || !body.pause) return "a save needs the schedule, pause and run blocks";
  if (!["times", "every"].includes(s.mode))
    return "config.toml: [schedule] mode must be times or every";
  if (!s.times.length || s.times.length > limits.max_times || !s.times.every((t) => TIME.test(t)))
    return `config.toml: [schedule] times must be 1 to ${limits.max_times} times as HH:MM`;
  if (new Set(s.times).size !== s.times.length)
    return "config.toml: [schedule] times has a duplicate";
  if (!s.days.length || !s.days.every((d) => WEEK.includes(d)))
    return "config.toml: [schedule] days must hold at least one day";
  if (!limits.every_hours.includes(s.every_hours))
    return "config.toml: [schedule] every_hours isn't allowed";
  if (s.mode === "every" && !(s.start < s.end))
    return "config.toml: [schedule] start must be before end";
  if (!inRange(r.per_run, limits.per_run)) return "config.toml: [run] per_run must be 1 to 10";
  if (!inRange(r.search_rounds, limits.search_rounds))
    return "config.toml: [run] search_rounds must be 1 to 5";
  return null;
}

/** The handler for the settings routes, started from the scenario's name (read on each call). */
export function makeJobhuntSettings({ getScenario, record }) {
  const state = seedState(getScenario());

  const fail = (res, json, code, error) => json(res, code, { error });

  function save(res, body, json) {
    const scenario = getScenario();
    if (scenario === "settings-refuse")
      return fail(res, json, 400, "the scheduled task couldn't be changed: Access is denied.");
    const words = refusal(body, showJson(state, scenario).limits);
    if (words) return fail(res, json, 400, words);
    const { schedule, pause, run, scan } = body;
    Object.assign(state.settings, { schedule, pause, run, ...(scan && { scan }) });
    record("settings", "run settings saved");
    setTimeout(() => json(res, 200, showJson(state, scenario)), SAVE_MS);
  }

  function addNote(res, body, json) {
    const text = typeof body.text === "string" ? body.text.trim() : "";
    if (!text || text.length > 500)
      return fail(res, json, 400, "a note is 1 to 500 characters of plain text");
    if (state.notes.length >= 30)
      return fail(res, json, 400, "30 notes is the most: remove an old one first");
    const id = `n-${(state.nextNote++).toString(16).padStart(8, "0")}`;
    const at = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000)
      .toISOString()
      .slice(0, 19);
    state.notes.unshift({ id, at, text, file: typeof body.file === "string" ? body.file : null });
    record("note", "note sent to jobhunt");
    json(res, 200, { notes: state.notes, notes_unreadable: 0 });
  }

  function removeNote(res, body, json) {
    const at = state.notes.findIndex((note) => note.id === body.id);
    if (at < 0) return fail(res, json, 400, `no note '${String(body.id)}'`);
    state.notes.splice(at, 1);
    record("note", "note removed");
    json(res, 200, { notes: state.notes, notes_unreadable: 0 });
  }

  async function attach(req, res, url, json) {
    const name = url.searchParams.get("name") ?? "";
    if (!EXTENSIONS.test(name) || /[\\/:]/.test(name) || name.startsWith(".."))
      return fail(
        res,
        json,
        400,
        "attachments are .pdf, .docx, .md or .txt files with a plain name",
      );
    let size = 0;
    for await (const chunk of req) {
      size += chunk.length;
      if (size > MAX_ATTACH_BYTES) return fail(res, json, 413, "that file is over 5 MB");
    }
    const day = new Date().toLocaleDateString("en-CA");
    const file = `${day}-${name.replace(/[^A-Za-z0-9._-]+/g, "-")}`;
    record("note", `attached ${file}`);
    json(res, 200, { file });
  }

  /** Answers the five routes; false for any other path. */
  async function handle(req, res, url, { json, readJson }) {
    const path = url.pathname;
    if (!path.startsWith("/api/tools/jobhunt/")) return false;
    const scenario = getScenario();
    if (path.endsWith("/run-settings") && req.method === "GET") {
      if (scenario === "settings-unavailable")
        return (json(res, 200, { available: false, words: NOT_AVAILABLE }), true);
      if (scenario === "settings-error")
        return (fail(res, json, 502, "jobhunt failed: the job runner didn't answer"), true);
      return (json(res, 200, { available: true, ...showJson(state, scenario) }), true);
    }
    if (req.method !== "POST") return false;
    if (path.endsWith("/attachment")) return (await attach(req, res, url, json), true);
    const routes = { "run-settings": save, notes: addNote, "notes/remove": removeNote };
    const route = routes[path.slice("/api/tools/jobhunt/".length)];
    if (!route) return false;
    route(res, await readJson(req), json);
    return true;
  }

  return { handle };
}
