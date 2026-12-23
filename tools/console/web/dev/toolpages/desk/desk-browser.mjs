// Canned Browser data for the mock (mock-desk.mjs). Scenarios: normal (12 sites, four saved
// downloads), allow-all, no-sites (an empty allowlist, downloads kept), empty (no sites and
// nothing downloaded), problem (--check exits 2) and pending (browser.toml holds changes that
// aren't allowed yet). The rules themselves live in mock-browser-rules.mjs. File names include
// markup, shown as text.
const MS_PER_HOUR = 3_600_000;
const iso = (ms) => new Date(ms).toISOString();

export const SITES = [
  "github.com",
  "*.github.com",
  "*.githubassets.com",
  "*.githubusercontent.com",
  "amazon.com",
  "*.amazon.com",
  "*.media-amazon.com",
  "wikipedia.org",
  "*.wikipedia.org",
  "login.example.com",
  "portal.example.com",
];
export const PROBLEM = 'config problem: [policy] allow: bad host pattern "**.example"';

const download = (name, bytes, hoursAgo) => ({
  name,
  bytes,
  modified: iso(Date.now() - hoursAgo * MS_PER_HOUR),
});

/** The config check the view and `show` carry. */
export function browserCheck(scenario) {
  const { words, fix } = browserWords(scenario);
  return { ok: scenario !== "problem", words, fix };
}

/** The `view` part; `rules` is the mock's rules object (mock-browser-rules.mjs). */
export function browserView(scenario, rules) {
  const isEmpty = scenario === "empty";
  const files = isEmpty
    ? []
    : [
        download("Budget-v3.xlsx", 1258291, 2),
        download("lease.pdf", 412345, 30),
        download("<img src=x onerror=alert(1)>.pdf", 2048, 90),
        download("receipt (1).pdf", 880, 400),
      ];
  return {
    check: browserCheck(scenario),
    rules: rules.show("desktop", browserCheck(scenario)),
    downloads: {
      enabled: true,
      folder: "tools/browser/.downloads",
      total: files.length,
      files,
    },
    cookies: isEmpty ? null : { bytes: 3174, modified: iso(Date.now() - 3 * MS_PER_HOUR) },
  };
}

/** The `advanced` part. */
export function browserAdvanced() {
  return {
    duo: {
      voice_heads_up: true,
      site_names: { "login.example.com": "Work login" },
      code_relay_sites: [],
    },
    profiles: [
      { folder: "tools/browser/.profile", use: "desktop", present: true },
      { folder: "tools/browser/.profile-jobs", use: "jobs runner", present: true },
      { folder: "tools/browser/.profile-checker", use: "visit checker", present: false },
    ],
    cookie_file: "tools/browser/.state/cookies.bin",
    cookies: { bytes: 3174, modified: iso(Date.now() - 3 * MS_PER_HOUR) },
    docker: {
      config_present: false,
      image: "built",
      built_at: "2026-12-01T10:00:00.123456789Z",
      detail: null,
    },
    config_file: "tools/browser/browser.toml",
    downloads_folder: "tools/browser/.downloads",
  };
}

/** The seeded Recent activity rows. */
export function browserActivity() {
  return [
    ["download", "saved Budget-v3.xlsx (1.2 MB)"],
    ["cookies", "saved cookies written on a clean close"],
    ["download", "saved lease.pdf (402.7 KB)"],
  ].map(([kind, text], index) => ({
    at: iso(Date.now() - (index + 1) * 70 * 60_000),
    kind,
    text,
  }));
}

/** The status words, fix and check state per scenario (desk-status.mjs). */
export function browserWords(scenario) {
  if (scenario === "problem") {
    return {
      words: PROBLEM,
      fix: "Fix tools/browser/browser.toml, then check again.",
      command: null,
      state: "down",
    };
  }
  if (scenario === "allow-all") {
    return { words: "config OK, every site allowed", fix: null, command: null, state: "active" };
  }
  if (scenario === "no-sites" || scenario === "empty") {
    return {
      words: "config OK, but no site is allowed yet",
      fix: "Add the sites it may open on the Browser page.",
      command: null,
      state: "active",
    };
  }
  if (scenario === "pending") {
    return {
      words: "config OK, 12 sites allowed; file changes wait for your Allow",
      fix: "Open the Browser page to allow or undo the changes in browser.toml.",
      command: null,
      state: "active",
    };
  }
  return { words: "config OK, 12 sites allowed", fix: null, command: null, state: "active" };
}
