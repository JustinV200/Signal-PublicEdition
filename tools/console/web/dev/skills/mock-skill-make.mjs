// The skills mock's Make one with Claude (c05): POST /api/skills/make starts a run (202),
// which shows as a scratch manager in the agent tree, grows its percent, then leaves a draft
// under Not approved and a feed note. POST /api/skills/make/stop ends a run early.
// Limit: while a run is going the mock's tree shows only main and the scratch manager.
import { emitMainBusy } from "../mock-agents.mjs";

const MANAGER_ID = "mgr-skill-1";
const APPEARS_MS = 1000;
const STEP_MS = 3000;
const DRAFT_NAME = "meeting-notes-2";
const DRAFT_SOURCE =
  "folder C:\\Users\\you\\Signal\\.claude\\worktrees\\skill-meeting-notes\\.signal-skill-draft\\meeting-notes-2";
const BUSY = "A skill is already being made. Wait for it to finish.";
const NOT_INSTALLED =
  "Make one needs the skill-creator skill, and it isn't installed. Use Import to add it (a folder or a git URL), then try again.";
const NOT_SCRATCH = "That isn't a skill being made, so it wasn't stopped.";
const STOPPED_NOTE = "The scratch manager stopped or ran out of time before it finished.";

let run = null;

function node(id, role, name, extra) {
  return {
    id,
    role,
    name,
    parent: role === "main" ? null : "main-0001",
    repo: "Signal",
    state: "idle",
    is_live: true,
    cost_usd: 0,
    model: "opus",
    ctx_pct: 12,
    current_task: "",
    branch: null,
    error: null,
    queued_count: 0,
    subagents: [],
    ...extra,
  };
}

function emitRunning(emit, pct) {
  const manager = node(MANAGER_ID, "manager", "Skill: meeting notes", {
    state: "working",
    model: "sonnet",
    progress_pct: pct,
    current_task: "Writing the skill",
    branch: "scratch/skill-meeting-notes",
  });
  emit("tree", { tree: { main: node("main-0001", "main", "main"), managers: [manager] } });
}

function endRun(emit) {
  run?.timers.forEach(clearTimeout);
  run = null;
  emitMainBusy(emit, false);
}

function begin({ emit, newId, store }) {
  const after = (ms, act) => setTimeout(act, ms);
  const timers = [
    after(APPEARS_MS, () => emitRunning(emit, 40)),
    after(APPEARS_MS + STEP_MS, () => emitRunning(emit, 80)),
    after(APPEARS_MS + 2 * STEP_MS, () => {
      store.pending.push({ name: DRAFT_NAME, source: DRAFT_SOURCE, importedAt: Date.now() });
      emit("note", {
        id: newId("n"),
        at: new Date().toISOString(),
        text: `Made '${DRAFT_NAME}'. It's under Not approved in Settings > Skills.`,
      });
      endRun(emit);
    }),
  ];
  run = { timers };
}

/** The make routes; false when the route isn't one of them. */
export async function handleMake(req, res, url, ctx) {
  const { json, readJson, emit, newId, args, store } = ctx;
  if (req.method !== "POST") return false;
  if (url.pathname === "/api/skills/make") {
    await readJson(req);
    const hasCreator =
      store.catalog.some((s) => s.name === "skill-creator") && !args["no-skill-creator"];
    if (!hasCreator) json(res, 409, { error: NOT_INSTALLED });
    else if (run) json(res, 409, { error: BUSY });
    else {
      begin({ emit, newId, store });
      json(res, 202, { id: newId("m") });
    }
    return true;
  }
  if (url.pathname !== "/api/skills/make/stop") return false;
  const body = await readJson(req);
  if (!run || body.agent !== MANAGER_ID) {
    json(res, 409, { error: NOT_SCRATCH });
    return true;
  }
  endRun(emit);
  emit("note", { id: newId("n"), at: new Date().toISOString(), text: STOPPED_NOTE });
  json(res, 200, { stopped: true });
  return true;
}
