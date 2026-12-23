// The mock's model menu (spec design/m5/models, section 3): the routes behind the tree's model
// button, with every state of its panel. `--model-menu <state>` picks one at start;
// `GET /api/mock/model-menu?state=<state>`, signed in, changes it while running (then open a panel again).
// States: menu (default), refused (a switch fails), stopped, open-elsewhere, local-off,
// linux-only, local-down, none-loaded, loading (never answers), cant-read, old-daemon,
// slow-switch (stays on `Switching to…`). Moving to another source (unit U4b): in `menu`, press a
// Local row of Job applications for the question; `switching` shows that agent writing notes and
// `switch-failed` the line after a move that didn't work. Hooked from mock-agents.mjs; `withModel` gives the
// tree's nodes their label, source and reason. Daemon down is mock-agents' `--daemon-down`.

const ABLITERATED = "Its file isn't pinned. Pin it in Settings > Models.";
const SLOW_WORDS = "Not loaded yet, so the first reply is slow.";
const USAGE = "Claude weekly 74% used, resets Thu 09:00.";
const SWITCH_WAIT_MS = 60_000;
const MOVE_MS = 2500;
/** The agent the `switching` and `switch-failed` states are about. */
const MOVER = "mgr-jobs";
const MOVE_TARGET = "example-27b, local";

const WHOLE_REFUSED = {
  stopped: "It isn't running, so its model can't change.",
  "open-elsewhere":
    "It's open in VS Code or a terminal, so its model can't change from here. Close it there and resume it first.",
};
const LOCAL_OFF = {
  "local-off": "Local models are off in Settings > Models.",
  "linux-only": "Local agents run only on the Linux install for now.",
  "local-down": "No local model is running at 127.0.0.1:1234.",
};

const CLAUDE = [
  ["fable", "Fable", 1],
  ["opus", "Opus", 2],
  ["sonnet", "Sonnet", 3],
  ["haiku", "Haiku", 4],
  ["opus[1m]", "Opus, 1M context", 2],
  ["sonnet[1m]", "Sonnet, 1M context", 3],
];
const LOCAL = [
  "example-27b",
  "example-9b",
  "example-4b",
  "example-120b",
  "example-27b-abliterated",
  "example-12b-abliterated",
  "example-4b-abliterated",
];

const claude = (model, label, why) => ({ model, model_label: label, model_why: why });
/** What each mock agent runs on. An agent not listed runs on Sonnet with no reason kept. */
const PROFILES = {
  "main-0001": claude("opus", "Opus", "Your pick for new sessions."),
  "mgr-jobs": claude("sonnet", "Sonnet", "Small job, and Claude's weekly window is 74% used."),
  "mgr-digest": claude(
    "local/example-27b",
    "example-27b, local",
    "You asked for local models on this job.",
  ),
  "mgr-fail": claude(
    "local/example-12b-abliterated",
    "example-12b-abliterated, local",
    "Asked for by name.",
  ),
};
const SUBAGENTS = {
  "sub-live": { model: "sonnet", model_label: "Sonnet" },
  "sub-1": { model: "sonnet", model_label: "Sonnet" },
  "sub-a": { model: null, model_label: "model not named" },
  "sub-done": { model: null, model_label: "model not named" },
};

const state = { demo: null, moving: {} };

const switchLine = (to_label, is_running, text) => ({
  to_label,
  state: is_running ? "writing_notes" : "failed",
  text,
});
const writingNotes = (label) => switchLine(label, true, `Switching to ${label}: writing notes…`);
const DEMO_SWITCHES = {
  switching: writingNotes(MOVE_TARGET),
  "switch-failed": switchLine(
    MOVE_TARGET,
    false,
    `Couldn't switch to ${MOVE_TARGET}: the model didn't load. It keeps Sonnet and its conversation.`,
  ),
};

const sourceOf = (model) => (model.startsWith("local/") ? "local" : "claude");

/** The node with its model's label, source and reason, and each subagent's model. */
export function withModel(node) {
  const profile = PROFILES[node.id] ?? claude("sonnet", "Sonnet", null);
  return {
    ...node,
    ...profile,
    model_switch:
      state.moving[node.id] ?? (node.id === MOVER ? (DEMO_SWITCHES[state.demo] ?? null) : null),
    source: sourceOf(profile.model),
    subagents: node.subagents.map((sub) => ({
      model: null,
      model_label: null,
      ...sub,
      ...SUBAGENTS[sub.id],
    })),
  };
}

function option(ref, label, tier, current, extra = {}) {
  const isCurrent = ref === current;
  return {
    ref,
    label,
    tier,
    how: "live",
    is_current: isCurrent,
    refused: null,
    note: null,
    ...extra,
  };
}

/** What `switch_options` would answer for this agent in this state. */
function menu(agent, demo) {
  const current = (PROFILES[agent] ?? { model: "sonnet" }).model;
  const mine = sourceOf(current);
  const whole = WHOLE_REFUSED[demo] ?? null;
  const group = (source, title, refused, options) => {
    const how = source === mine ? "live" : "restart";
    const rows = options.map((row) => ({ ...row, how }));
    return { source, title, how, refused, options: rows };
  };
  const claudeRows = CLAUDE.map(([ref, label, tier]) =>
    option(ref, label, tier, current, {
      refused: ref === "fable" ? "Above the highest model agents may use (opus)." : null,
    }),
  );
  const localRows = LOCAL.map((id, index) =>
    option(`local/${id}`, `${id}, local`, null, current, {
      refused: /abliterated/.test(id) ? ABLITERATED : null,
      note: index === 0 && demo !== "none-loaded" ? "Loaded." : SLOW_WORDS,
    }),
  );
  const localOff = LOCAL_OFF[demo] ?? null;
  const keptRows = localOff ? localRows.filter((row) => row.is_current) : localRows;
  return {
    usage: USAGE,
    refused: whole,
    groups: [
      group("claude", "Claude", null, claudeRows),
      group("local", "Local, on this PC", localOff, keptRows),
    ],
  };
}

/** The menu's routes; false when the route isn't one of them. */
export async function handleModelMenu(req, res, url, { json, readJson, emitTree, args }) {
  const path = url.pathname;
  state.demo ??= args["model-menu"] ?? "menu";
  if (path === "/api/mock/model-menu") {
    state.demo = url.searchParams.get("state") ?? "menu";
    state.moving = {};
    emitTree();
    return (json(res, 200, { state: state.demo }), true);
  }
  if (path === "/api/agent/models" && req.method === "GET") {
    if (state.demo === "loading") return true; // Never answered: the reading line stays.
    if (state.demo === "cant-read")
      return (json(res, 502, { error: "the sessions daemon isn't answering" }), true);
    if (state.demo === "old-daemon") {
      const error = "This needs a newer sessions daemon. Restart it, then try again.";
      return (json(res, 502, { error }), true);
    }
    return (json(res, 200, menu(url.searchParams.get("agent"), state.demo)), true);
  }
  if (path === "/api/agent/model" && req.method === "POST") {
    const { agent, model } = await readJson(req);
    if (state.demo === "slow-switch") await new Promise((done) => setTimeout(done, SWITCH_WAIT_MS));
    if (state.demo === "refused") {
      const error = "the server at 127.0.0.1:1234 didn't answer in time";
      return (json(res, 502, { error }), true);
    }
    const found = menu(agent, state.demo)
      .groups.flatMap((group) => group.options)
      .find((row) => row.ref === model);
    const label = found?.label ?? model;
    const moved = () => {
      delete state.moving[agent];
      PROFILES[agent] = claude(model, label, "You picked it.");
      emitTree();
    };
    if (found?.how === "restart") {
      state.moving[agent] = writingNotes(label);
      emitTree();
      setTimeout(moved, MOVE_MS);
      return (json(res, 200, { state: "started", label }), true);
    }
    moved();
    return (json(res, 200, { state: "switched", label }), true);
  }
  if (path === "/api/agent/subagent-model" && req.method === "POST") {
    await readJson(req);
    return (json(res, 200, { asked: true }), true);
  }
  return false;
}
