// Canned KeyForge data for the mock (mock-desk.mjs): the model, two adapters and three CSVs of
// the design, in the scenarios normal, missing (no best_model.pt), empty (no CSVs) and
// config-error (the view fails with the check's words).
const MS_PER_HOUR = 3_600_000;
const iso = (ms) => new Date(ms).toISOString();
const MODEL_DIR = "C:\\Models\\KeyForge";

/** The `view` part, or null for a config error (the caller fails the part). */
export function keyforgeView(scenario) {
  if (scenario === "config-error") return null;
  const isMissing = scenario === "missing";
  const csv = (name, bytes, rows, hoursAgo) => ({
    name,
    bytes,
    modified: iso(Date.now() - hoursAgo * MS_PER_HOUR),
    rows,
  });
  const files =
    scenario === "empty"
      ? []
      : [
          csv("notes.csv", 81234, 2310, 1),
          csv("essay-draft.csv", 40210, 1180, 30),
          csv("<img src=x onerror=alert(1)>.csv", 910, 24, 200),
        ];
  return {
    check: {
      ok: !isMissing,
      words: isMissing ? "best_model.pt not found" : "ready: model 705 MB, 2 adapters",
      fix: isMissing
        ? `Run \`uv run --project tools/keyforge keyforge model download\`, or put your own best_model.pt and cont_stats.json in ${MODEL_DIR}.`
        : null,
    },
    model_dir: MODEL_DIR,
    users_dir: `${MODEL_DIR}\\users`,
    model_files: { "best_model.pt": isMissing ? null : 739246080, "cont_stats.json": 2048 },
    tokenizer_cached: true,
    adapters: [
      { name: "alex", bytes: 1234567, modified: iso(Date.now() - 72 * MS_PER_HOUR) },
      { name: "ana", bytes: 1198000, modified: iso(Date.now() - 400 * MS_PER_HOUR) },
    ],
    output: { dir: "tools/keyforge/output", total: files.length, files },
  };
}

/** The `advanced` part. */
export function keyforgeAdvanced() {
  return {
    output_dir: "C:\\code\\Signal\\tools\\keyforge\\output",
    config_file: "C:\\code\\Signal\\tools\\keyforge\\.state\\keyforge.toml",
    config_present: true,
  };
}

/** The seeded Recent activity rows. */
export function keyforgeActivity() {
  return [
    ["written", "notes.csv written (2310 keystrokes)"],
    ["written", "essay-draft.csv written (1180 keystrokes)"],
    ["opened", "window opened from this page"],
  ].map(([kind, text], index) => ({
    at: iso(Date.now() - (index + 1) * 55 * 60_000),
    kind,
    text,
  }));
}
