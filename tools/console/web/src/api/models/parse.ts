// Shape checks for the model settings and the model list: every value from the server is
// untrusted until it passes one.
import { dictList, isDict, numberOrNull, stringOr } from "../parseFields";
import { ROLES } from "./types";
import type {
  AddressCheck,
  Catalog,
  CatalogModel,
  CatalogSource,
  ModelSettings,
  ModelStyle,
  PinState,
  PinStateName,
} from "./types";

const PIN_STATES: readonly PinStateName[] = [
  "none",
  "checking",
  "to_approve",
  "cant_check",
  "changed",
  "pinned",
];

function parsePin(value: unknown): PinState | null {
  if (!isDict(value)) return null;
  return {
    // A state this page doesn't know is never shown as pinned.
    state: PIN_STATES.find((state) => state === value.state) ?? "cant_check",
    since: numberOrNull(value.since),
    file: stringOr(value.file, ""),
    moreFiles: numberOrNull(value.more_files) ?? 0,
    size: numberOrNull(value.size) ?? 0,
    sha256: stringOr(value.sha256, ""),
    uploader: stringOr(value.uploader, ""),
    problem: stringOr(value.problem, ""),
    pinnedOn: stringOr(value.pinned_on, ""),
    normal: stringOr(value.normal, null),
  };
}

function parseAbliterated(value: unknown): ModelSettings["abliterated"] {
  const table = isDict(value) ? value : {};
  const roles = Array.isArray(table.write_roles) ? table.write_roles : [];
  const variant = isDict(table.variant) ? Object.entries(table.variant) : [];
  return {
    writeRoles: roles.filter((role): role is string => typeof role === "string"),
    rooms: table.rooms === true,
    variant: Object.fromEntries(
      variant.filter((entry): entry is [string, string] => typeof entry[1] === "string"),
    ),
  };
}

const STYLES: readonly ModelStyle[] = ["best", "balanced", "saver"];

const boolOrNull = (value: unknown): boolean | null => (typeof value === "boolean" ? value : null);

/** The `models.settings` block; null when it is missing (an older server). */
export function parseModelSettings(value: unknown): ModelSettings | null {
  if (!isDict(value) || !isDict(value.sources)) return null;
  const roles = isDict(value.roles) ? value.roles : {};
  const trials = isDict(value.trials) ? value.trials : {};
  const trial = isDict(trials.building) ? trials.building : null;
  const local = isDict(value.local) ? value.local : {};
  return {
    style: STYLES.find((style) => style === value.style) ?? "balanced",
    sources: {
      claude: value.sources.claude === true,
      codex: value.sources.codex === true,
      local: value.sources.local === true,
    },
    usageCap: value.usage_cap === "none" ? "none" : numberOrNull(value.usage_cap),
    roles: Object.fromEntries(
      ROLES.map((role) => [role, stringOr(roles[role], null)]),
    ) as ModelSettings["roles"],
    trial:
      trial && typeof trial.model === "string"
        ? { model: trial.model, passedOn: stringOr(trial.passed_on, "") }
        : null,
    localUrl: stringOr(local.base_url, ""),
    isUnreadable: value.is_unreadable === true,
    abliterated: parseAbliterated(value.abliterated),
  };
}

function parseModel(value: Record<string, unknown>): CatalogModel[] {
  if (typeof value.ref !== "string") return [];
  return [
    {
      ref: value.ref,
      label: stringOr(value.label, value.ref),
      tier: numberOrNull(value.tier),
      isAgentRanked: value.is_agent_ranked === true,
      rankedAs: stringOr(value.ranked_as, null),
      reason: stringOr(value.reason, null),
      isLoaded: boolOrNull(value.is_loaded),
      context: numberOrNull(value.context),
      isAbliterated: value.is_abliterated === true,
      pin: parsePin(value.pin),
    },
  ];
}

function parseSource(value: Record<string, unknown>): CatalogSource[] {
  if (typeof value.source !== "string") return [];
  const warnings = Array.isArray(value.warnings) ? value.warnings : [];
  return [
    {
      source: value.source,
      isInstalled: value.is_installed === true,
      isSignedIn: boolOrNull(value.is_signed_in),
      problem: stringOr(value.problem, null),
      warnings: warnings.filter((w): w is string => typeof w === "string"),
      server: stringOr(value.server, null),
      models: dictList(value.models).flatMap(parseModel),
    },
  ];
}

/** GET /api/models/catalog. Throws on a reply without sources. */
export function parseCatalog(value: unknown): Catalog {
  if (!isDict(value) || !Array.isArray(value.sources))
    throw new Error("the model list came back in a shape this page doesn't know");
  return { sources: dictList(value.sources).flatMap(parseSource) };
}

/** POST /api/models/check-local. Anything unknown reads as silent: nothing gets saved. */
export function parseCheck(value: unknown): AddressCheck {
  const dict = isDict(value) ? value : {};
  const state = dict.state === "answers" || dict.state === "refused" ? dict.state : "silent";
  return { state, words: stringOr(dict.words, "") };
}
