// Canned job hunt data for the mock (mock-desk.mjs). Scenarios: normal (the last run finished),
// going (a run's log shows), stopped (after Stop run), failed, no-task, task-off, empty (no
// applications) and csv-error (applications.csv fails on line 14, with the rows before it).
// The rows cover every look: applied, partial, flagged, the skip reasons, failed, needs info, a
// link that isn't http(s) and markup in the notes (shown as text).
const MS_PER_DAY = 86_400_000;
const MS_PER_HOUR = 3_600_000;
const NOW = Date.now();
const iso = (ms) => new Date(ms).toISOString();
/** `YYYY-MM-DD` in the local zone, `back` days before today. */
const day = (back) => new Date(NOW - back * MS_PER_DAY).toLocaleDateString("en-CA");
const LOG_NAME = `${day(0)}-140001.log`;
const RUN_AT = `${day(0)} 14:00`;

const app = (back, company, title, status, extra = {}) => ({
  date: day(back),
  company,
  title,
  location: "Remote",
  url: `https://jobs.example.com/${company.toLowerCase().replace(/\W+/g, "-")}`,
  ats: "greenhouse",
  status,
  notes: "",
  ...extra,
});

const OLDER = [
  "Acme",
  "Contoso",
  "Fabrikam",
  "Tailspin",
  "Litware",
  "Proseware",
  "Adatum",
  "Woodgrove",
  "Lucerne",
];

function rows() {
  const first = [
    app(0, "Northwind", "Software Engineer", "applied", {
      notes: "Tailored resume uploaded.",
    }),
    app(0, "Globex", "Software Engineer I", "applied", { ats: "ashby" }),
    app(0, "Initech", "Software Engineer", "partial", {
      notes: "Upload failed after the questions; the form was left half filled.",
    }),
    app(0, "Umbrella", "Software Engineer", "flagged-ref", {
      ats: "workday",
      notes: "Never-apply company (references); emailed to you.",
    }),
    app(1, "Hooli", "Software Engineer, Platform", "skipped-owner-applied", { ats: "ashby" }),
    app(1, "Vandelay", "Associate Software Engineer", "skipped-needs-account", { ats: "workday" }),
    app(1, "Stark", "Software Engineer", "skipped-captcha", {
      url: "javascript:alert(1)",
      notes: "<img src=x onerror=alert(1)> CAPTCHA on submit",
    }),
    app(2, "Soylent", "Software Engineer I", "failed", {
      notes: "Review agent blocked the submit: a field asked for a value that isn't in profile.md.",
    }),
    app(3, "Wonka", "Software Engineer", "needs-info", {
      ats: "lever",
      notes: "Asks for pronunciation of your name and a work-sample link.",
    }),
  ];
  const older = OLDER.map((name, i) => app(4 + i, name, "Software Engineer", "applied"));
  const more = OLDER.map((name, i) => app(10 + i, `${name} Labs`, "Backend Engineer", "applied"));
  return [...first, ...older, ...more].sort((a, b) => b.date.localeCompare(a.date));
}

const LAST7 = { applied: 4, partial: 1, flagged: 1, skipped: 3, failed: 1, "needs-info": 1 };

/** status.ps1's words and fix for `scenario`; one copy for the view and the Status row. */
export function jobhuntRunWords(scenario) {
  const [words, fix] = {
    going: [`a run is going (started ${RUN_AT})`, null],
    stopped: [`last run stopped by you (${RUN_AT})`, null],
    failed: [`the last run (${RUN_AT}) ended with code 1`, `See tools/jobhunt/.logs/${LOG_NAME}.`],
    empty: ["set up, no run yet", "It runs on its schedule once the schedule step is done."],
  }[scenario] ?? [`last run finished (${RUN_AT})`, null];
  return { words, fix };
}

/** The `view` part. */
export function jobhuntView(scenario) {
  const isGoing = scenario === "going";
  const all = scenario === "empty" ? [] : rows();
  const { words, fix } = jobhuntRunWords(scenario);
  const state = { going: "going", stopped: "stopped", failed: "failed", empty: "none" }[scenario];
  const taskState = scenario === "task-off" ? "off" : "on";
  const hasTask = scenario !== "no-task";
  return {
    run: {
      state: state ?? "finished",
      words,
      fix: scenario === "empty" ? null : fix,
      at: scenario === "empty" ? null : RUN_AT,
    },
    task: hasTask
      ? {
          state: taskState,
          running: isGoing,
          next_run: taskState === "on" ? iso(new Date().setHours(20, 0, 0, 0)) : null,
        }
      : { state: "missing", running: false, next_run: null },
    task_error: null,
    log: isGoing
      ? {
          name: LOG_NAME,
          tail: [
            `${day(0)}T14:02:11 claude: C:\\bin\\claude.exe`,
            `${day(0)}T14:02:12 args: -p go --permission-mode bypassPermissions`,
            "Board scan: 42 candidates after the filters",
            "Application 3 of 5: Fabrikam, Backend Engineer (greenhouse)",
            "Tailoring the resume: 4 edits, one page, reviewer says PASS",
            "Filling the form: 11 fields from profile.md",
            "Fresh-context review of the page text and values: PASS",
            "Submitted. Confirmation page shows 'Thanks for applying'.",
          ],
        }
      : null,
    applications: {
      rows: scenario === "csv-error" ? all.slice(0, 5) : all,
      total: scenario === "csv-error" ? 5 : all.length,
      applied_today: all.filter((r) => r.date === day(0) && r.status === "applied").length,
      last7: scenario === "empty" ? {} : LAST7,
      error:
        scenario === "csv-error"
          ? "applications.csv couldn't be read (line 14: ',' expected after '\"')"
          : null,
    },
  };
}

/** The `advanced` part. */
export function jobhuntAdvanced() {
  return {
    accounts: [
      { host: "acme.wd5.myworkdayjobs.com", status: "created", updated: iso(NOW - 5 * MS_PER_DAY) },
      { host: "jobs.lever.co", status: "pending", updated: iso(NOW - MS_PER_HOUR) },
    ],
    accounts_error: null,
    applications: { path: "life/areas/job-search/applications.csv", rows: 27 },
    paths: {
      records: "life/areas/job-search/applications",
      runbook: "life/areas/job-search/runbook.md",
      profile: "life/areas/job-search/profile.md",
      logs: "tools/jobhunt/.logs",
    },
    last_scan: { name: `candidates-${day(0)}-0900.csv`, at: `${day(0)} 09:00`, rows: 42 },
    emailed: 14,
    jobs_profile_present: true,
  };
}

/** The seeded Recent activity rows. */
export function jobhuntActivity() {
  return [
    ["run", `run ended: last run finished (${RUN_AT})`],
    ["application", "applied: Globex · Software Engineer I"],
    ["application", "applied: Northwind · Software Engineer"],
    ["run", `run started (${LOG_NAME})`],
  ].map(([kind, text], index) => ({
    at: iso(Date.now() - (index + 1) * 40 * 60_000),
    kind,
    text,
  }));
}

const CONFIG = "tools/jobhunt/config.toml";
const RUNBOOK = "life/areas/job-search/runbook.md";
const PROFILE = "life/areas/job-search/profile.md";

/** Job hunt's 9 basic and 4 advanced rows across three files; Phone is still a placeholder.
 * `row` builds one setting row (desk-status.mjs). */
export function jobhuntSettings(row) {
  const basic = (file, id, type, value, description, extra = {}) =>
    row(file, id, type, value, { description, ...extra });
  return [
    basic(CONFIG, "run.per_run", "int", 5, "The most applications one run submits", {
      min: 1,
      max: 10,
      unit: "applications",
    }),
    basic(
      RUNBOOK,
      "Digest email every N applications",
      "int",
      10,
      "Draft a digest email after this many new applications",
      { min: 1, max: 500, unit: "applications" },
    ),
    basic(RUNBOOK, "Tailor resume", "bool", true, "Tailor your resume to each posting"),
    basic(
      PROFILE,
      "Resume Word file",
      "str",
      "resume.docx",
      "The .docx your resume PDF was made from",
      { choices_from: "jobhunt/resume-files" },
    ),
    basic(PROFILE, "Name", "str", "Alex Morgan", "Your full name as it goes on applications"),
    basic(
      PROFILE,
      "Email to apply with",
      "str",
      "alex@example.com",
      "The email address applications use",
    ),
    basic(PROFILE, "Phone", "str", "", "Your phone number", { is_placeholder: true }),
    basic(
      PROFILE,
      'City for "current location" fields',
      "str",
      "Paris, France",
      "Your city for current-location fields",
    ),
    basic(
      PROFILE,
      "Salary field required",
      "str",
      "€50,000 to €60,000; €55,000",
      "Your answer when a salary field is required",
    ),
    ...[
      [
        "Stop after jobs attempted",
        "int",
        12,
        "A run stops starting new applications after this many jobs",
        { min: 1, max: 500, unit: "jobs" },
      ],
      [
        "Stop after minutes",
        "int",
        150,
        "A run stops starting new applications after this many minutes",
        { min: 1, max: 1440, unit: "minutes" },
      ],
      [
        "Tailor model",
        "str",
        "fable",
        "The model the resume tailor runs on",
        {
          choices: ["fable", "opus", "sonnet", "haiku"],
          is_model: true,
          recommended: "fable",
          hint: "Fable recommended: it edits your resume, where an invented line costs most. Applies from the next run.",
        },
      ],
      [
        "Tailor effort",
        "str",
        "high",
        "The reasoning effort the resume tailor runs at",
        { choices: ["low", "medium", "high", "xhigh", "max"] },
      ],
    ].map(([id, type, value, description, extra]) =>
      basic(RUNBOOK, id, type, value, description, { level: "advanced", ...extra }),
    ),
  ];
}
