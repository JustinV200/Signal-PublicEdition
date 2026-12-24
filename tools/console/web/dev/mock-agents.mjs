// The mock's agent side (spec 7.1-7.4, 7.16): the daemon's tree (main, a
// manager with a subagent), a waiting approval, a reply mid-stream, full auto,
// the agent routes, the saved look and full auto. `--theme <slug>`,
// `--high-contrast`, `--full-auto` and `--main-stopped` pick what the page
// starts on (`--questions main` shows main as asking); `--managers many|crowded|none` fills
// the sessions page (one manager per task status; `crowded` adds six more done) or empties it,
// `--no-tree` never sends the tree (the page's loading state) and `--daemon-down` says the
// sessions daemon isn't answering (the tree's "sessions daemon isn't answering" state); a pick in Settings
// (POST appearance, POST full-auto) holds until the mock restarts.
import { handleHomeTree, homeTreeEvent, seedHomeTree } from "./agents/mock-home-tree.mjs";
import { handleModelMenu, withModel } from "./agents/mock-model-menu.mjs";
import { handleOwnerStart } from "./agents/mock-owner-start.mjs";
import { handleThrottled, seedThrottled, withWaits } from "./agents/mock-throttled.mjs";
import { handleNamed, namedNodes } from "./settings/mock-named.mjs";

export const MAIN_ID = "main-0001";
export const MANAGER_ID = "mgr-jobs";
const APPROVAL_ID = "a-0000beef";
const STREAM_PART = { agent: MAIN_ID, messageId: "msg_live", part: 0 };
const STREAM_STEP_MS = 400;

function node(id, role, name, extra) {
  return {
    id,
    role,
    name,
    parent: role === "main" ? null : MAIN_ID,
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
    room_mark: null,
    needs_owner_at: null,
    named: null,
    ...extra,
  };
}

const SUBAGENT = (id, kind, state, progress) => ({
  id,
  kind,
  description: progress,
  state,
  progress,
  steps: [],
});

/** The managers `--managers` asks for: one per task status, plus a failed one for Restart. */
function extraManagers(kind) {
  const task = (id, name, extra) =>
    node(id, "manager", name, { branch: `mgr/${id}`, cost_usd: 0.5, ...extra });
  const done = (index) =>
    task(`mgr-done-${index}`, `Finished job ${index}`, { progress_pct: 100, state: "idle" });
  const many = [
    task("mgr-build", "Phase 2 M2 wave 0", {
      state: "working",
      progress_pct: 58,
      ctx_pct: 41,
      current_task: "Build the tool pages",
      subagents: [
        SUBAGENT("sub-a", "implementer", "running", "writing the sessions page"),
        SUBAGENT("sub-b", "reviewer", "done", "found two minors"),
      ],
    }),
    task("mgr-review", "Digest template", { state: "idle", progress_pct: 80 }),
    task("mgr-queued", "Weekly plan", { state: "stopped", progress_pct: 0 }),
    task("mgr-fail", "Scheduler cleanup", { state: "error", error: "the CLI exited with code 2" }),
    done(1),
    done(2),
  ];
  const crowded = Array.from({ length: 6 }, (_, index) => done(index + 3));
  return kind === "crowded" ? [...many, ...crowded] : many;
}

/** The tree the mock starts with; `mainState` overrides main's state (the send flow's turn). */
function tree(args, mainState) {
  // Main asks one of --questions' asks (mock-questions): its row reads `asking`.
  const asksMain = typeof args.questions === "string" && args.questions.split(",").includes("main");
  const main = args["main-stopped"]
    ? node(MAIN_ID, "main", "main", { state: "stopped", is_live: false, ctx_pct: null })
    : node(MAIN_ID, "main", "main", {
        state: "working",
        cost_usd: 1.42,
        ctx_pct: 31,
        current_task: "Answering: what needs me today?",
        ...(asksMain ? { state: "asking" } : {}),
        ...(mainState ? { state: mainState } : {}),
      });
  // mock-home-tree.mjs
  if (args["home-tree"]) return withModels(withWaits(homeTreeEvent(args, main, mainState)));
  const manager = node(MANAGER_ID, "manager", "Job applications", {
    state: approvalAnswered ? "working" : "awaiting_permission",
    cost_usd: 0.87,
    ctx_pct: 58,
    model: "sonnet",
    current_task: "Follow up on the data analyst role",
    progress_pct: 40,
    branch: "mgr/job-applications",
    subagents: [
      {
        id: "sub-1",
        kind: "Explore",
        description: "Find the posting",
        state: "running",
        progress: "Reading the posting's page",
        steps: [],
      },
    ],
  });
  const kind = args.managers;
  const named = namedNodes(args.named, node);
  if (kind === "none") return withModels({ tree: { main, managers: named } });
  const extras = kind === "many" || kind === "crowded" ? extraManagers(kind) : [];
  return withModels({ tree: { main, managers: [manager, ...extras, ...named] } });
}

// A named manager's node already carries its own model.
const withOwnModel = (agent) => (agent.named ? agent : withModel(agent));

/** The tree with each agent's model in words and why (mock-model-menu.mjs). */
function withModels({ tree: { main, managers } }) {
  return { tree: { main: withModel(main), managers: managers.map(withOwnModel) } };
}

/** Main working (true) or idle (false), as the daemon's tree says while a turn runs. */
export function emitMainBusy(emit, busy) {
  emit("tree", tree(seedFlags, busy ? "working" : "idle"));
}

// The `--managers` choice, kept for the trees later sends emit.
const seedFlags = {};
// Set by Allow or Deny: the manager stops waiting on the card, so its tree row says so.
let approvalAnswered = false;

/** Replays the agent events a page gets on connect, then grows the live reply. */
export function seedAgents(emit, args) {
  seedFlags.managers = args.managers;
  seedFlags.named = args.named;
  seedFlags["home-tree"] = args["home-tree"];
  seedHomeTree(args, () => emit("tree", tree(seedFlags)));
  seedThrottled(emit, args);
  if (args["daemon-down"]) emit("daemon", { up: false });
  if (!args["no-tree"]) emit("tree", tree(args));
  emit("full_auto", { on: Boolean(args["full-auto"]) });
  emit("approval", {
    id: APPROVAL_ID,
    agent: MANAGER_ID,
    route: "console",
    repo: "Signal",
    tool: "mcp__mail__send",
    description: "Send the follow-up email to hiring@northwind.example",
    at: new Date().toISOString(),
  });
  if (args["main-stopped"]) return;
  const words = "You have **two things** waiting: an approval for Job applications, and".split(" ");
  words.forEach((word, index) =>
    setTimeout(
      () =>
        emit("delta", {
          id: `d${index}`,
          turnId: "t1",
          ...STREAM_PART,
          text: `${index ? " " : ""}${word}`,
        }),
      index * STREAM_STEP_MS,
    ),
  );
}

/** The canned words the send flows stream, and the pause between them. */
export const REPLY_STREAM_TEXT = "Looking at that now, one moment while I check the details.";
export const REPLY_STEP_MS = 300;

/**
 * Streams `text` word by word as `delta` events for one reply part, then calls `done`.
 * @param {(name: string, data: object) => void} emit The stream's emit.
 * @param {{agent: string, messageId: string, text: string, stepMs: number}} part
 * @param {() => void} done Runs after the last word (the finished message goes there).
 */
export function streamReply(emit, { agent, messageId, text, stepMs }, done) {
  const words = text.split(" ");
  words.forEach((word, index) =>
    setTimeout(
      () =>
        emit("delta", {
          id: `${messageId}-d${index}`,
          turnId: messageId,
          agent,
          messageId,
          part: 0,
          text: `${index ? " " : ""}${word}`,
        }),
      index * stepMs,
    ),
  );
  setTimeout(done, words.length * stepMs);
}

// The saved look, from the flags until a pick replaces it.
let look = null;

/** The agent routes, the saved look and full auto; false when the route isn't one of them. */
export async function handleAgents(req, res, url, { json, readJson, emit, args }) {
  const emitTree = () => emit("tree", tree(seedFlags));
  if (await handleNamed(req, res, url, { json, readJson, emitTree, args })) return true;
  if (await handleModelMenu(req, res, url, { json, readJson, emitTree, args })) return true;
  if (await handleHomeTree(req, res, url, { json, readJson, emitTree, args })) return true;
  if (await handleThrottled(req, res, url, { json, readJson, emit, emitTree })) return true;
  if (await handleOwnerStart(req, res, url, { json, readJson, args })) return true;
  look ??= { theme: args.theme ?? "quiet-desk", highContrast: Boolean(args["high-contrast"]) };
  if (url.pathname === "/api/settings/appearance" && req.method === "GET")
    return (json(res, 200, look), true);
  if (url.pathname === "/api/settings/appearance" && req.method === "POST") {
    const { theme = look.theme, highContrast = look.highContrast } = await readJson(req);
    look = { theme, highContrast };
    return (json(res, 200, look), true);
  }
  if (url.pathname === "/api/full-auto" && req.method === "POST") {
    const { on } = await readJson(req);
    emit("full_auto", { on: Boolean(on) });
    return (json(res, 200, { on: Boolean(on) }), true);
  }
  if (url.pathname === "/api/approve" && req.method === "POST") {
    const { id, allow } = await readJson(req);
    emit("approval_resolved", {
      id: `r-${id}`,
      approvalId: id,
      agent: MANAGER_ID,
      allow,
      outcome: "answered",
    });
    approvalAnswered = true;
    emit("tree", tree(seedFlags));
    return (json(res, 200, { answered: true }), true);
  }
  if (url.pathname === "/api/agent/start-main" && req.method === "POST") {
    emit("tree", tree(seedFlags));
    return (json(res, 200, { ok: true }), true);
  }
  if (["/api/agent/clear", "/api/agent/restart"].includes(url.pathname) && req.method === "POST")
    return (json(res, 200, { ok: true }), true);
  return false;
}
