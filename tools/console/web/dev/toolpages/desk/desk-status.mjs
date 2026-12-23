// The desk pages' `status` part and settings rows for the mock (mock-desk.mjs): each tool's
// check row in its scenario, the registry facts the frame shows, and its settings rows.
import { deskModelRows } from "../model-rows.mjs";
import { browserWords } from "./desk-browser.mjs";
import { jobhuntRunWords, jobhuntSettings } from "./desk-jobhunt.mjs";
const MS_PER_HOUR = 3_600_000;
const iso = (ms) => new Date(ms).toISOString();

/** Registry facts per tool; the names are the setup wizard's. */
export const DESK_REGISTRY = {
  "trading-desk": {
    name: "Trading desk",
    platform: "Windows + Linux (untested)",
    mcp: [],
    hooks: [],
    stateFolder: "tools/trading-desk/.state",
  },
  keyforge: {
    name: "KeyForge",
    platform: "Windows",
    mcp: [],
    hooks: [],
    stateFolder: "tools/keyforge/.state",
  },
  jobhunt: {
    name: "Job hunt",
    platform: "Windows",
    mcp: [],
    hooks: [],
    stateFolder: "tools/jobhunt/.state",
  },
  browser: {
    name: "Browser",
    platform: "Windows",
    mcp: ["browser", "browser-docker"],
    hooks: [],
    stateFolder: "tools/browser/.state",
  },
  vault: {
    name: "Vault",
    platform: "Windows",
    mcp: [],
    hooks: [],
    stateFolder: null,
  },
};

const TRADING_RUN = "uv run --project tools/trading-desk --frozen --no-sync trading-desk run";
const KEYFORGE_FIX =
  "Run `uv run --project tools/keyforge keyforge model download`, or put your own best_model.pt and cont_stats.json in C:\\Models\\KeyForge.";

/** Job hunt's status.ps1 words per scenario; a failed run is the one that is Down. */
function jobhuntWords(scenario) {
  const { words, fix } = jobhuntRunWords(scenario);
  return { words, fix, command: null, state: scenario === "failed" ? "down" : "active" };
}

/** Vault's verify words: setup's plain ones, since `vault list` prints no summary line. */
function vaultWords(scenario) {
  if (scenario === "no-vault" || scenario === "malformed") {
    return {
      words: "check failed (exit 2)",
      fix: "Create the vault again with setup vault.",
      command: null,
      state: "down",
    };
  }
  return { words: "installed", fix: null, command: null, state: "active" };
}

/** The tool's words, fix and command in `scenario` (what its check prints); null fix when fine. */
function checkWords(tool, scenario) {
  if (tool === "jobhunt") return jobhuntWords(scenario);
  if (tool === "browser") return browserWords(scenario);
  if (tool === "vault") return vaultWords(scenario);
  if (tool === "trading-desk") {
    if (scenario === "down") {
      return {
        words: "installed, 3 books, daemon not running",
        fix: "Start the daemon, then check again.",
        command: TRADING_RUN,
        state: "down",
      };
    }
    if (scenario === "config-error") {
      return {
        words: "config error",
        fix: "config.toml: [[books]] 2 has no name. Fix tools/trading-desk/config.toml, then check again.",
        command: null,
        state: "down",
      };
    }
    return {
      words: scenario === "empty" ? "running, 0 books" : "running, 3 books",
      fix: null,
      command: null,
      state: "active",
    };
  }
  if (scenario === "missing") {
    return { words: "best_model.pt not found", fix: KEYFORGE_FIX, command: null, state: "down" };
  }
  if (scenario === "config-error") {
    return {
      words: "keyforge.toml: unknown key(s) ['models']",
      fix: "Fix tools/keyforge/.state/keyforge.toml (see keyforge.example.toml), then check again.",
      command: null,
      state: "down",
    };
  }
  return { words: "ready: model 705 MB, 2 adapters", fix: null, command: null, state: "active" };
}

/** A tool's `setup status --json` row for `scenario` and the `--page-health` flag. */
function statusRow(tool, scenario, health) {
  const facts = DESK_REGISTRY[tool];
  const check = checkWords(tool, scenario);
  const base = {
    id: tool,
    name: facts.name,
    platform: facts.platform,
    supported_here: true,
    setup_status: "done",
    state: check.state,
    words: check.words,
    fix: check.fix,
    command: check.command,
    wired: true,
    detected: false,
    venv_hint: null,
    active: true,
  };
  if (health === "off") return { ...base, active: false };
  if (health === "not-set-up") {
    return { ...base, state: "not_set_up", setup_status: "", words: "not set up", wired: false };
  }
  if (health === "down" && base.state === "active") {
    return { ...base, state: "down", words: "check failed (exit 1)", fix: "Check again." };
  }
  return base;
}

/** A tool's scheduled task row (null: no task, or a missing one). */
function autostartRow(tool, scenario) {
  if (tool === "trading-desk") {
    return {
      name: "Signal trading-desk daemon",
      state: "on",
      running: scenario !== "down",
      next_run: null,
      last_run: iso(Date.now() - 6 * MS_PER_HOUR),
      last_result: "ok",
      when: { kind: "logon" },
    };
  }
  if (tool !== "jobhunt" || scenario === "no-task") return null;
  const isOn = scenario !== "task-off";
  return {
    name: "Signal job applications",
    state: isOn ? "on" : "off",
    running: scenario === "going",
    next_run: isOn ? iso(new Date().setHours(20, 0, 0, 0)) : null,
    last_run: iso(Date.now() - 6 * MS_PER_HOUR),
    last_result: scenario === "failed" ? "failed" : "ok",
    when: { kind: "daily", times: ["20:00"] },
  };
}

/** A tool's `status` part data. */
export function deskStatusData(tool, scenario, health, checkedAt) {
  const facts = DESK_REGISTRY[tool];
  return {
    row: statusRow(tool, scenario, health),
    checked_at: iso(checkedAt),
    mcp: facts.mcp,
    hooks: facts.hooks,
    autostart: autostartRow(tool, scenario),
    autostart_error: null,
    state_folder: facts.stateFolder,
  };
}

const row = (file, id, type, value, extra = {}) => ({
  id,
  file,
  group: "",
  value,
  default: value,
  type,
  level: "basic",
  description: "",
  hint: "",
  min: null,
  max: null,
  choices: null,
  choices_from: null,
  unit: null,
  is_placeholder: false,
  ...extra,
});

/** The desk tools' settings rows (the frame's Settings form). */
export function deskSettings(tool) {
  if (tool === "jobhunt") return jobhuntSettings(row);
  if (tool === "trading-desk") {
    const file = "tools/trading-desk/config.toml";
    return [
      row(file, "notifier.kind", "str", "none", {
        description: "Where the desk's texts (trades, big wins, the daily summary) go",
        choices: ["none", "webhook", "rcs"],
        hint: "none: the console only; webhook: also set webhook_url in config.toml by hand; rcs: texts you (needs the Texts tool set up)",
      }),
      row(file, "big_win.pct", "int", 5, {
        level: "advanced",
        min: 1,
        max: 1000,
        unit: "%",
        description: "Book gain over its pot, in %, that texts you",
        hint: "re-arms at each further step",
      }),
      ...deskModelRows(),
    ];
  }
  if (tool === "browser") return browserSettings();
  if (tool === "vault") return [];
  const file = "tools/keyforge/.state/keyforge.toml";
  return [
    row(file, "model_dir", "str", "C:\\Models\\KeyForge", {
      description: "Folder holding best_model.pt and cont_stats.json",
      hint: "an absolute folder path",
    }),
    row(file, "users_dir", "str", "C:\\Models\\KeyForge\\users", {
      description: "Folder of per-user adapters (<name>/adapter.pt)",
      hint: "an absolute folder path",
    }),
  ];
}

/** Browser's one basic row and two advanced ones (the frame's Settings form and drawer). */
function browserSettings() {
  const file = "tools/browser/browser.toml";
  return [
    row(file, "downloads.enabled", "bool", true, {
      description: "Save downloads to the downloads folder",
      hint: "yes or no",
    }),
    row(file, "uploads.roots", "list", ["../../life", ".downloads"], {
      level: "advanced",
      description: "Folders upload_file may send from",
      hint: "folders relative to tools/browser",
    }),
    row(file, "browser.headless", "bool", false, {
      level: "advanced",
      description: "Hide the browser window",
      hint: "yes or no",
    }),
  ];
}
