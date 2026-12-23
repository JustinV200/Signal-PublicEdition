// The mock backend's model strip block (signal_console.models): what the
// orchestrator runs next and every choice the
// pickers offer, the model ceiling ("Highest model agents may use"), and `applyPick` for
// POST /api/models. Split out of mock-server.mjs.
const CEILING_CHOICES = [null, "haiku", "sonnet", "opus", "fable"];

/**
 * The mock's models block for `--ceiling none|haiku|sonnet|opus|fable|unreadable`
 * (default none). `unreadable` is a bad ceiling file: agents are capped at sonnet.
 * @param {string | true | undefined} ceilingFlag The flag's value.
 * @returns {object} A fresh block, which POST /api/models changes in place.
 */
export function mockModels(ceilingFlag) {
  const unreadable = ceilingFlag === "unreadable";
  const named = CEILING_CHOICES.includes(ceilingFlag) ? ceilingFlag : null;
  return {
    ...MODELS,
    orchestrator: { next: { ...MODELS.orchestrator.next } },
    agents: { ceiling: unreadable ? "sonnet" : named, unreadable },
  };
}

const MODELS = {
  orchestrator: {
    next: { model: null, effort: "high" },
  },
  choices: {
    orchestrator: {
      model: [
        null,
        "default",
        "best",
        "fable",
        "opus",
        "sonnet",
        "haiku",
        "opus[1m]",
        "sonnet[1m]",
        "opusplan",
      ],
      effort: [null, "low", "medium", "high", "xhigh"],
    },
    agents: { ceiling: CEILING_CHOICES },
  },
};

/**
 * Applies a model strip pick to `models` in place, like the real server's
 * apply_pick (orchestrator picks are for the next session).
 *
 * @param {object} models The live models block (MODELS).
 * @param {{target?: unknown, field?: unknown, index?: unknown}} pick The request body.
 * @returns {string | null} Why the pick is refused, or null when applied.
 */
export function applyPick(models, { target, field, index }) {
  const choices = models.choices[target]?.[field];
  if (!Array.isArray(choices) || !Number.isInteger(index) || !(index in choices))
    return "no such choice";
  if (target === "agents") models.agents = { ceiling: choices[index], unreadable: false };
  else models.orchestrator.next[field] = choices[index];
  return null;
}
