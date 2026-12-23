// The mock's Settings > Models: the settings block, the model list and the four routes.
// `--models <state>` picks what it shows: untouched (default), loaded, none-loaded,
// local-down, linux-only, no-opencode, network, not-signed-in, signin-unknown, local-only,
// claude-off, daemon-down, unreadable, save-failed, advanced. An address with port 8080 is
// silent, one off this PC is refused. Nothing here asks any real model server.
// Abliterated files: pins-wait (not pinned, checking, to approve), pins-done (pinned with the
// version on, changed, refused), pins-on (the same with every opt-in on) and pins-typed (an
// uploader to type). A started check is ready to approve after CHECK_MS. No file is read.
const LOCAL_ON = [
  "loaded",
  "none-loaded",
  "local-down",
  "linux-only",
  "no-opencode",
  "network",
  "local-only",
  "claude-off",
  "advanced",
  "pins-wait",
  "pins-done",
  "pins-on",
  "pins-typed",
];
const CANT_RUN = {
  "linux-only": "Local agents run only on the Linux install for now.",
  "no-opencode": "OpenCode isn't installed.",
};
const DOWN_WORDS = "the sessions daemon isn't answering";
const CHECK_MS = 4000;
const NORMAL = "local/example-27b";
const [VARIANT, BIG, SMALL] = [
  "local/example-27b-abliterated",
  "local/example-12b-abliterated",
  "local/example-4b-abliterated",
];
const FOUND = {
  state: "to_approve",
  file: "example-model-with-a-long-file-name-Q4_K_M-00001-of-00002.gguf",
  more_files: 2,
  size: 17627968000,
  sha256: "4f1c9a7e02d85b3366c0e19f7ad2b4585e90c7713b6da82f14e05c9bd3a7f621",
  uploader: "example-uploader",
};
const PINNED = { state: "pinned", pinned_on: "2027-01-22" };
const since = () => Math.floor(Date.now() / 1000);

/** Each abliterated model's pin state, by ref; the pin route changes them. */
function mockPins(mode) {
  const done = {
    [VARIANT]: { ...PINNED, normal: NORMAL },
    [BIG]: { state: "changed", normal: null },
    [SMALL]: { state: "cant_check", problem: "Signal can't check this model's file." },
  };
  if (mode === "pins-done" || mode === "pins-on") return done;
  if (mode === "pins-wait") return { [BIG]: { state: "checking", since: since() }, [SMALL]: FOUND };
  if (mode === "pins-typed") return { [VARIANT]: { ...FOUND, uploader: "" } };
  return {};
}

let pins = {};

/** The `models.settings` block for `--models`. */
export function mockSettings(mode = "untouched") {
  const isAdvanced = mode === "advanced";
  const isAllOn = mode === "pins-on";
  pins = mockPins(mode);
  return {
    version: 1,
    style: "balanced",
    sources: {
      claude: !["local-only", "claude-off"].includes(mode),
      codex: false,
      local: LOCAL_ON.includes(mode),
    },
    usage_cap: isAdvanced ? 35 : null,
    roles: {
      orchestration: null,
      planning: null,
      building: null,
      reviewing: isAdvanced ? "local/example-27b" : null,
      design: null,
    },
    trials: {},
    local: { base_url: "http://127.0.0.1:1234" },
    abliterated: {
      write_roles: isAllOn ? ["main", "manager", "building", "reviewing"] : [],
      rooms: isAllOn,
      variant: mode === "pins-done" || isAllOn ? { [NORMAL]: VARIANT } : {},
    },
    is_unreadable: mode === "unreadable",
  };
}

const claude = (ref, label, tier, extra = {}) => ({
  ref,
  label,
  tier,
  is_agent_ranked: false,
  ranked_as: null,
  reason: null,
  ...extra,
});
const ranked = (id, tier, reason = "Tier carried over, not checked yet") => ({
  ranked_as: id,
  reason,
  is_agent_ranked: true,
  tier,
});
const CLAUDE = [
  claude("fable", "Fable", 1, { ranked_as: "claude-fable-5-2", reason: "Top Claude tier" }),
  claude("opus", "Opus", 2, ranked("claude-opus-5-6", 2)),
  claude("sonnet", "Sonnet", 3, ranked("claude-sonnet-5-6", 3)),
  claude("haiku", "Haiku", 4, { ranked_as: "claude-haiku-5-5", reason: "Below Sonnet" }),
  claude("default", "Claude's default", null),
  claude("best", "Best available", null),
  claude("opus[1m]", "Opus, 1M context", 2, ranked("claude-opus-5-6", 2)),
  claude("sonnet[1m]", "Sonnet, 1M context", 3, ranked("claude-sonnet-5-6", 3)),
  claude("opusplan", "Opus to plan, Sonnet to work", null),
];
const LOCAL_IDS = [
  "example-27b",
  "example-9b",
  "example-4b",
  "example-27b-abliterated",
  "example-12b-abliterated",
  "example-4b-abliterated",
  "example-120b",
];

/** The mock's ranking rows of local models, by id; the ranking route changes them. */
const rows = new Map();

function localModels(mode) {
  return LOCAL_IDS.map((id) => {
    const row = rows.get(id);
    const isAbliterated = /abliterated|uncensored|heretic/.test(id);
    return {
      ref: `local/${id}`,
      label: `${id}, local`,
      tier: row?.tier ?? null,
      is_agent_ranked: false,
      ranked_as: row ? id : null,
      reason: row?.reason ?? null,
      is_loaded: mode !== "none-loaded" && id === "example-27b",
      context: 32768,
      is_abliterated: isAbliterated,
      pin: isAbliterated ? (pins[`local/${id}`] ?? { state: "none" }) : null,
    };
  });
}

function catalog(mode) {
  const isDown = mode === "local-down";
  const cantRun = CANT_RUN[mode];
  const downWords = "No local model is running at 127.0.0.1:1234.";
  return {
    sources: [
      {
        source: "claude",
        is_installed: true,
        is_signed_in: mode === "not-signed-in" ? false : mode === "signin-unknown" ? null : true,
        problem: null,
        warnings: [],
        server: null,
        models: CLAUDE,
      },
      {
        source: "local",
        is_installed: !cantRun,
        is_signed_in: null,
        problem: cantRun ?? (isDown ? downWords : null),
        warnings:
          mode === "network"
            ? [
                "This model server is open to your network. In LM Studio, turn off 'Serve on Local Network'.",
              ]
            : [],
        server: isDown ? null : "lm_studio",
        models: isDown ? [] : localModels(mode),
      },
    ],
  };
}

function check(url) {
  if (!/^http:\/\/(127\.0\.0\.1|localhost|\[::1\]):\d+(\/v1)?\/?$/.test(url))
    return {
      state: "refused",
      words:
        "The address has to be on this PC: http://127.0.0.1, http://localhost or http://[::1], with a port.",
    };
  const address = url.replace(/^http:\/\//, "").replace(/(\/v1)?\/?$/, "");
  if (address.endsWith(":8080"))
    return { state: "silent", words: `Nothing answers at ${address}.` };
  return { state: "answers", words: "LM Studio answers there with 7 models." };
}

function choose(settings, { field, value }) {
  const [key, name] = String(field).split(".");
  if (key === "allow") allow(settings.abliterated, name, value);
  else if (key === "variant") {
    if (value.use === null) delete settings.abliterated.variant[value.normal];
    else settings.abliterated.variant[value.normal] = value.use;
  } else if (key === "source") settings.sources[name] = value;
  else if (key === "role") settings.roles[name] = value;
  else if (key === "trial") {
    if (value === null) delete settings.trials.building;
    else settings.trials.building = { model: value, passed_on: "2027-01-25" };
  } else if (key === "local_url") settings.local.base_url = value;
  else settings[key] = value;
  settings.is_unreadable = false;
}

function allow(table, name, value) {
  if (name === "rooms") table.rooms = value;
  else {
    const others = table.write_roles.filter((role) => role !== name);
    table.write_roles = value ? [...others, name] : others;
  }
}

function pinAction({ model, action }) {
  if (action === "stop" || action === "unpin") delete pins[model];
  else if (action === "approve")
    pins[model] = { ...PINNED, normal: model === VARIANT ? NORMAL : null };
  else {
    const checking = { state: "checking", since: since() };
    pins[model] = checking;
    setTimeout(() => {
      if (pins[model] === checking) pins[model] = FOUND;
    }, CHECK_MS);
  }
  return { ok: true };
}

function rank({ model, tier, reason, confirm }) {
  const claudeRows = CLAUDE.filter((row) => row.ranked_as === model);
  if (confirm) {
    for (const row of claudeRows) row.is_agent_ranked = false;
    return { row: { model } };
  }
  if (tier === null) rows.delete(model);
  else rows.set(model, { tier, reason });
  return { row: tier === null ? null : { model, tier, reason } };
}

/**
 * Answers the Settings > Models routes.
 * @returns {Promise<boolean>} Whether the request was one of them.
 */
export async function handleModelSettings(req, res, url, { json, readJson, state, emit, mode }) {
  const path = url.pathname;
  if (!path.startsWith("/api/models/")) return false;
  const isDown = mode === "daemon-down";
  if (path === "/api/models/catalog") {
    if (isDown) json(res, 502, { error: DOWN_WORDS });
    else json(res, 200, catalog(mode));
    return true;
  }
  const body = await readJson(req);
  if (path === "/api/models/check-local") {
    if (isDown) json(res, 502, { error: DOWN_WORDS });
    else json(res, 200, check(String(body.url)));
  } else if (path === "/api/models/pin") {
    json(res, 200, pinAction(body));
  } else if (path === "/api/models/ranking") {
    json(res, 200, rank(body));
  } else if (mode === "save-failed") {
    json(res, 409, { error: "the settings file is in use" });
  } else {
    choose(state.models.settings, body);
    emit("state", state);
    json(res, 200, state.models.settings);
  }
  return true;
}
