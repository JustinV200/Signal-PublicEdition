// Canned data for the analysis chamber's page (toolpages-data.mjs re-exports it): its
// settings rows as setup's real schema has them, its runs (a long list with `isMany`) and `status <id>` for a run.
import { chamberModelRows } from "./model-rows.mjs";

const MS_PER_MINUTE = 60_000;
const MS_PER_HOUR = 60 * MS_PER_MINUTE;
const iso = (ms) => new Date(ms).toISOString();

const CHAMBER_FILE = "tools/analysis-chamber/config.toml";
const row = (id, type, value, extra = {}) => ({
  id,
  file: CHAMBER_FILE,
  group: "",
  value,
  default: value,
  type,
  level: "basic",
  description: "",
  hint: "",
  unit: null,
  min: null,
  max: null,
  is_placeholder: false,
  ...extra,
});

/** The analysis chamber's settings rows, as its real schema has them (usage and sessions have none). */
export function chamberSettings() {
  return [
    row("private_root", "str", "<your private folder>", {
      description: "Folder for personal runs and unapproved plans",
      hint: "outside the repo, never published; %VAR% environment variables work",
      is_placeholder: true,
      default: "",
    }),
    row("signup_mail_account", "str", "", {
      description: "The one mailbox (address) the signup agent may read for verification mails",
      hint: "leave empty to turn the API-key signup tool off",
      choices_from: "mail/accounts",
      empty_label: "none (signup tool off)",
    }),
    row("max_parallel_runs", "int", 2, {
      level: "advanced",
      description: "Most runs active at once",
      hint: "more approved runs wait in the queue",
      unit: "runs",
      min: 1,
      max: 10,
    }),
    row("analyses_root", "str", "analyses", {
      level: "advanced",
      description: "Folder for non-personal runs",
      hint: "relative paths resolve against the Signal repo root",
    }),
    row("kit_venv", "str", "%LOCALAPPDATA%\\analysis-chamber\\kit-venv", {
      level: "advanced",
      description: "Where the shared analysis kit venv lives",
      hint: "changing it later means building the kit again",
    }),
    ...chamberModelRows(),
  ];
}

const RUN = (run_id, question, phase, status, percent, extra = {}) => ({
  run_id,
  question,
  phase,
  status,
  percent,
  queue_position: null,
  personal: false,
  updated_at: iso(Date.now() - 5 * MS_PER_MINUTE),
  last_error: null,
  ...extra,
});

/** The chamber's runs, newest first; six states for the page's matrix. `isMany` appends 40
 *  older ones (every 4th failed) for paging and Hide all failed. */
export function chamberRuns(isMany = false) {
  const older = isMany
    ? Array.from({ length: 40 }, (_, i) => {
        const n = i + 1;
        const updated_at = iso(Date.now() - (n + 1) * MS_PER_HOUR);
        return n % 4 === 0
          ? RUN(`run-old-${n}`, `Older question ${n}`, "collect", "failed", 30, {
              updated_at,
              last_error: "the source went away",
            })
          : RUN(`run-old-${n}`, `Older question ${n}`, "report", "done", 100, { updated_at });
      })
    : [];
  return [
    RUN("run-plan-1", "Which heat pump suits an old house?", "plan", "awaiting_approval", 5),
    RUN("run-queued-2", "Which language should I learn next?", "plan", "queued", 0, {
      queue_position: 2,
    }),
    RUN("run-live-3", "How is the market for used electric cars?", "analyse", "running", 55),
    RUN("run-done-4", "Deep analysis of Signal itself", "report", "done", 100, { personal: true }),
    RUN("run-fail-5", "Compare two internet plans", "collect", "failed", 30, {
      last_error: "the collect step lost its source list",
    }),
    RUN("run-stop-6", "What is a carbon budget?", "critique", "cancelled", 70),
    ...older,
  ];
}

/** `analysis-chamber status <id>` for a run: the list row plus what Details shows. */
export function runStatus(run) {
  const isDone = run.status === "done";
  return {
    ...run,
    created_at: iso(Date.now() - 3 * MS_PER_HOUR),
    sources_count: 12,
    report_format: isDone ? "html" : null,
    outputs: isDone
      ? {
          report: `C:\\Signal\\analyses\\${run.run_id}\\report.html`,
          notes: `C:\\Signal\\analyses\\${run.run_id}\\notes.md`,
        }
      : {},
    run_dir: `C:\\Signal\\analyses\\${run.run_id}`,
    ...(isDone && !run.personal
      ? { publish: { html_path: `C:\\Signal\\analyses\\${run.run_id}\\report.html` } }
      : {}),
  };
}
