// What a role's select offers, why a pick in it would be skipped, and Advanced's summary. Pure.
import { ROLES } from "../../../api";
import type { Catalog, ModelSettings, Role } from "../../../api";
import type { SelectOption } from "../../../ui";
import { isAboveCeiling } from "../../modelTier";
import { findModel, modelsOf, nameOf } from "../modelNames";

export const LET_IT_DECIDE = "Let it decide";
/** Names for no one model, which stay with Main's picks. */
const NO_ONE_MODEL = ["default", "best", "opusplan"];

export const localChoices = (catalog: Catalog | null) =>
  modelsOf(catalog, "local").filter((model) => !model.isAbliterated);

/**
 * What a pick the select lacks needs said after its name: ` (above the ceiling)`, ` (local
 * server not running)` when the local server answered nothing, ` (not found)`; else "".
 */
export function missingPickWords(
  pick: string,
  catalog: Catalog | null,
  ceiling: string | null,
): string {
  const isLocal = pick.startsWith("local/");
  if (!isLocal && isAboveCeiling(pick, ceiling)) return " (above the ceiling)";
  if (!catalog || findModel(catalog, pick)) return "";
  const local = catalog.sources.find((row) => row.source === "local");
  return isLocal && local && local.server === null ? " (local server not running)" : " (not found)";
}

/**
 * The select's options. Claude's above the ceiling are left out; local models aren't capped.
 * A pick the list lacks stays, saying why.
 */
export function roleOptions(
  pick: string | null,
  catalog: Catalog | null,
  ceiling: string | null,
): SelectOption[] {
  const claude = modelsOf(catalog, "claude").filter(
    (model) => !NO_ONE_MODEL.includes(model.ref) && !isAboveCeiling(model.ref, ceiling),
  );
  const options = [
    { value: "", label: LET_IT_DECIDE },
    ...[...claude, ...localChoices(catalog)].map((m) => ({ value: m.ref, label: m.label })),
  ];
  if (pick && !options.some((option) => option.value === pick)) {
    options.push({
      value: pick,
      label: nameOf(pick, catalog) + missingPickWords(pick, catalog, ceiling),
    });
  }
  return options;
}

export function skipWords(
  role: Role,
  settings: ModelSettings,
  catalog: Catalog | null,
): string | null {
  const pick = settings.roles[role];
  if (!pick) return null;
  const isLocal = pick.startsWith("local/");
  if (!settings.sources[isLocal ? "local" : "claude"])
    return `${isLocal ? "Local models are" : "Claude is"} off, so it's skipped.`;
  const model = findModel(catalog, pick);
  if (role === "reviewing" && model && model.tier === null)
    return "It has no tier yet, so it's skipped for ranked models' work.";
  return null;
}

export function advancedSummary({ usageCap, roles }: ModelSettings): string {
  const cap =
    usageCap === null
      ? "usual usage limits"
      : usageCap === "none"
        ? "no usage cap"
        : `stops at ${usageCap}% of Claude's usage`;
  const picked = ROLES.filter((role) => roles[role]).length;
  const count = picked === 0 ? "no role" : picked === 1 ? "1 role" : `${picked} roles`;
  return `${cap}, ${count} picked`;
}
