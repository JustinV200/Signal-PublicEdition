// What the Settings > Models tests share: the settings and a small model list.
import type { Catalog, CatalogModel, CatalogSource, ModelSettings } from "../../../src/api";

export const settings = (extra: Partial<ModelSettings> = {}): ModelSettings => ({
  style: "balanced",
  sources: { claude: true, codex: false, local: false },
  usageCap: null,
  roles: {
    orchestration: null,
    planning: null,
    building: null,
    reviewing: null,
    design: null,
  },
  trial: null,
  localUrl: "http://127.0.0.1:1234",
  isUnreadable: false,
  abliterated: { writeRoles: [], rooms: false, variant: {} },
  ...extra,
});

export const model = (ref: string, extra: Partial<CatalogModel> = {}): CatalogModel => ({
  ref,
  label: ref,
  tier: null,
  isAgentRanked: false,
  rankedAs: null,
  reason: null,
  isLoaded: null,
  context: null,
  isAbliterated: false,
  pin: null,
  ...extra,
});

const OPUS_ROW = {
  tier: 2,
  isAgentRanked: true,
  rankedAs: "claude-opus-5-6",
  reason: "carried over",
};

export const source = (name: string, extra: Partial<CatalogSource> = {}): CatalogSource => ({
  source: name,
  isInstalled: true,
  isSignedIn: name === "claude" ? true : null,
  problem: null,
  warnings: [],
  server: name === "local" ? "lm_studio" : null,
  models:
    name === "claude"
      ? [model("opus", OPUS_ROW), model("opus[1m]", OPUS_ROW), model("haiku", { tier: 4 })]
      : [model("local/qwen", { label: "qwen, local", isLoaded: true, context: 32768 })],
  ...extra,
});

export const catalog = (...sources: CatalogSource[]): Catalog => ({
  sources: sources.length ? sources : [source("claude"), source("local")],
});

export const list = (found: Catalog | null, error: string | null = null) => ({
  catalog: found,
  error,
  isChecking: false,
  reload: async () => true,
  refresh: async () => true,
});
