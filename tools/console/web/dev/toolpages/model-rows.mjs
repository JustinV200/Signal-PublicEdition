// The mock's per-tool model settings rows, as setup's schemas serve them (`is_model`, the
// recommended pick and its hint). Every page that mocks one imports `modelRow` from here.

/** The aliases a model row offers (setup's MODEL_CHOICES). */
export const MODEL_CHOICES = [
  "default",
  "best",
  "fable",
  "opus",
  "sonnet",
  "haiku",
  "opus[1m]",
  "sonnet[1m]",
  "opusplan",
];

/** The four models the Agent tool takes by name (jobhunt's Tailor, sessions' implementers). */
export const NAMED_MODEL_CHOICES = ["fable", "opus", "sonnet", "haiku"];

/**
 * One model setting row.
 * @param {string} file The row's config file.
 * @param {string} id The setting key.
 * @param {string} value Its saved (and default) value.
 * @param {string} description The label.
 * @param {string} recommended The recommended pick.
 * @param {string} hint The reason, then when it applies.
 * @param {object} [extra] Overrides (`choices`, `level`).
 */
export function modelRow(file, id, value, description, recommended, hint, extra = {}) {
  return {
    id,
    file,
    group: "",
    value,
    default: value,
    type: "str",
    level: "advanced",
    description,
    hint,
    min: null,
    max: null,
    choices: MODEL_CHOICES,
    choices_from: null,
    unit: null,
    is_placeholder: false,
    recommended,
    is_model: true,
    ...extra,
  };
}

const CHAMBER = "tools/analysis-chamber/config.toml";
const DESK = "tools/trading-desk/config.toml";
const APPLIES_CHAMBER = "Applies after the chamber restarts.";
const APPLIES_DESK = "Applies after the desk restarts.";

/** The analysis chamber's four model rows. */
export function chamberModelRows() {
  return [
    modelRow(
      CHAMBER,
      "lead_model",
      "opus",
      "Model that plans each analysis and writes its synthesis",
      "opus",
      `Opus recommended: planning and synthesis are where depth matters most. ${APPLIES_CHAMBER}`,
    ),
    modelRow(
      CHAMBER,
      "critic_model",
      "opus",
      "Model that reviews the lead's work",
      "opus",
      `Opus recommended: keep the reviewer at the lead's tier or higher. ${APPLIES_CHAMBER}`,
    ),
    modelRow(
      CHAMBER,
      "qa_model",
      "opus",
      "Model that answers your questions about a run",
      "sonnet",
      `Sonnet recommended: it answers from a finished run's files. ${APPLIES_CHAMBER}`,
    ),
    modelRow(
      CHAMBER,
      "fetch_model",
      "sonnet",
      "Model that reads raw pages and signs up for API keys",
      "sonnet",
      `Sonnet recommended: no deep reasoning needed. ${APPLIES_CHAMBER}`,
    ),
  ];
}

/** The trading desk's four model rows. */
export function deskModelRows() {
  return [
    modelRow(
      DESK,
      "models.triage",
      "haiku",
      "Model that triages flags",
      "haiku",
      `Haiku recommended: it only flags what's worth a look; speed beats depth. ${APPLIES_DESK}`,
    ),
    modelRow(
      DESK,
      "models.decider",
      "opus",
      "Model that decides trades",
      "opus",
      `Opus recommended: real money, so the trade thesis gets the strongest model you allow. ${APPLIES_DESK}`,
    ),
    modelRow(
      DESK,
      "models.reviewer",
      "opus",
      "Model that reviews each order",
      "opus",
      `Opus recommended: it checks each order before it's placed; keep it at the decider's tier. ${APPLIES_DESK}`,
    ),
    modelRow(
      DESK,
      "models.research",
      "opus",
      "Model for pre-market research",
      "sonnet",
      `Sonnet recommended: it gathers pre-market news and sums it up. ${APPLIES_DESK}`,
    ),
  ];
}

/** The mail digest's two model rows. */
export function digestModelRows() {
  const file = "tools/mail-digest/mail-digest.toml";
  return [
    modelRow(
      file,
      "models.digest",
      "sonnet",
      "Model for the mail digest",
      "sonnet",
      "Sonnet recommended: careful enough with dates and todos; Opus costs more for little gain. Applies from the next run.",
      { level: "basic" },
    ),
    modelRow(
      file,
      "models.checker",
      "sonnet",
      "Model for the deadline checker",
      "sonnet",
      "Sonnet recommended: it turns web pages into dated items. Applies from the next run.",
    ),
  ];
}

/** The scheduler's one model row. */
export function schedulerModelRows() {
  return [
    modelRow(
      "tools/scheduler/config.toml",
      "agents.model",
      "default",
      "Model for scheduled agent runs that don't pick one",
      "default",
      "Use the default recommended: scheduled managers then follow the sessions manager setting. Applies from the next run.",
      { level: "basic" },
    ),
  ];
}

/** The sessions daemon's two model rows. */
export function sessionsModelRows() {
  const file = "tools/sessions/models.toml";
  return [
    modelRow(
      file,
      "models.manager",
      "default",
      "Model for managers started without one",
      "opus",
      "Opus recommended: managers plan and judge reviews, and Sonnet implementers need an Opus plan. Applies to the next manager.",
      { level: "basic" },
    ),
    modelRow(
      file,
      "models.implementer",
      "sonnet",
      "Model managers give their implementer subagents",
      "sonnet",
      "Sonnet recommended: Signal's rules have Sonnet implementers work from a detailed Opus plan. Applies to the next manager.",
      { level: "basic", choices: ["haiku", "sonnet", "opus", "fable"] },
    ),
  ];
}
