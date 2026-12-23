// The mock's skill table, read by both the slash-command routes (mock-commands.mjs) and the
// skills routes (mock-skills.mjs), so the composer's list and Settings > Skills agree.
export const REPO = "C:\\code\\Signal\\.claude\\skills\\";
export const USER = "C:\\Users\\you\\.claude\\skills\\";
export const PLUGIN = "C:\\Users\\you\\.claude\\plugins\\cc\\skills\\";

const PONYTAIL = "Lazy senior dev mode: the smallest change that fully solves the task.";

// The written `summary:` lines (the same sentences as the repo skills' frontmatter). A skill
// not named here has none, so it shows its description's first sentence as the fallback.
export const SUMMARIES = {
  setup: "Opens the setup window to add, change or remove Signal's tools, and gives a guided tour.",
  ponytail:
    "Makes Claude write the smallest change that does the job and reply in short, plain words.",
  council:
    "Puts a question to a panel of agents with different views, who debate it, vote and hand back a ruling.",
  copytone:
    "Writes or rewrites text and code so it sounds like you, using samples of your writing.",
  scope: "Interviews you question by question about a new project, then writes up a detailed spec.",
  run: "Starts the app and drives it so you can see a change working.",
};

/** A row's `summary` and `summaryFromDescription` fields, as the server sends them. */
export function summaryFields(name, description) {
  const written = SUMMARIES[name];
  if (written) return { summary: written, summaryFromDescription: false };
  const first = /^.*?[.!?](?=\s|$)/.exec(description);
  return { summary: first ? first[0] : description, summaryFromDescription: true };
}

// [name, source, folder, description, extra]; no description word starts with "mod".
export const SKILLS = [
  ["code-review", "repo", REPO, "Review the current diff for correctness bugs"],
  ["copytone", "repo", REPO, "Write prose in your voice"],
  ["council", "repo", REPO, "Convene a council on a decision"],
  ["dataviz", "repo", REPO, "Build a chart that reads clearly"],
  ["ponytail", "repo", REPO, PONYTAIL, { unique: false }],
  ["ponytail", "user", USER, PONYTAIL, { unique: false }],
  ["run", "repo", REPO, "Launch the app and see a change working"],
  ["scope", "repo", REPO, "An exhaustive interview that ends in a spec"],
  ["security-review", "plugin claude-code@official", PLUGIN, "Review pending changes for security"],
  ["setup", "repo", REPO, "Set up Signal or one of its tools"],
  ["simplify", "repo", REPO, "Clean up changed code for reuse"],
  ["skill-creator", "user", USER, "Create new skills and improve existing ones"],
  ["update-config", "repo", REPO, "Configure the harness through its settings"],
  [
    "My_Skill",
    "user",
    USER,
    "A skill with a bad name",
    { supported: false, reason: "Names use a-z, 0-9 and - (1 to 64 characters)." },
  ],
];
