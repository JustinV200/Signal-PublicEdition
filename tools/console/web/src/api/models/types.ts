// What Settings > Models reads and writes: the owner's model settings (in /api/state), the
// daemon's model list, and the answers to an address check and a ranking change.

export type ModelStyle = "best" | "balanced" | "saver";
export const ROLES = ["orchestration", "planning", "building", "reviewing", "design"] as const;
export type Role = (typeof ROLES)[number];
export type SourceName = "claude" | "codex" | "local";

/** model-settings.json as the console reads it; `isUnreadable` when the file is bad. */
export interface ModelSettings {
  style: ModelStyle;
  sources: Record<SourceName, boolean>;
  /** null: the usual limits; a percent; or no cap. */
  usageCap: number | "none" | null;
  roles: Record<Role, string | null>;
  /** The local model that passed the building trial. */
  trial: { model: string; passedOn: string } | null;
  localUrl: string;
  isUnreadable: boolean;
  abliterated: AbliteratedSettings;
}

export interface AbliteratedSettings {
  /** The helper jobs that may edit files and run commands. */
  writeRoles: string[];
  rooms: boolean;
  /** Normal model to the abliterated one new agents get. */
  variant: Record<string, string>;
}

export type PinStateName = "none" | "checking" | "to_approve" | "cant_check" | "changed" | "pinned";

/** An abliterated model's file: not pinned, being checked, waiting for a yes, or pinned. */
export interface PinState {
  state: PinStateName;
  /** When the running check began, in epoch seconds. */
  since: number | null;
  /** The main file's name, never its folder. */
  file: string;
  moreFiles: number;
  size: number;
  sha256: string;
  /** "" when the server names nobody: the owner types it. */
  uploader: string;
  problem: string;
  pinnedOn: string;
  /** The normal version's ref. */
  normal: string | null;
}

export type PinAction = "start" | "stop" | "approve" | "unpin";

export interface CatalogModel {
  ref: string;
  label: string;
  tier: number | null;
  isAgentRanked: boolean;
  /** The id of its row in the ranking table; null when it has none. */
  rankedAs: string | null;
  /** The row's reason. */
  reason: string | null;
  /** Local only; null when the server doesn't say. */
  isLoaded: boolean | null;
  /** Local only. */
  context: number | null;
  isAbliterated: boolean;
  /** Abliterated only. */
  pin: PinState | null;
}

export interface CatalogSource {
  source: string;
  isInstalled: boolean;
  /** null: not checked, or the check gave no answer. */
  isSignedIn: boolean | null;
  problem: string | null;
  warnings: string[];
  /** The local server's kind; null when nothing answered. */
  server: string | null;
  models: CatalogModel[];
}

export interface Catalog {
  sources: CatalogSource[];
}

export interface AddressCheck {
  state: "answers" | "silent" | "refused";
  words: string;
}

/** What the page showed of a ranking row, so a change since is refused; null for no row. */
export type ShownRow = { tier: number; reason: string } | null;

export type RankingChange =
  | { model: string; confirm: true; was: ShownRow }
  | { model: string; tier: number | null; reason: string; was: ShownRow };
