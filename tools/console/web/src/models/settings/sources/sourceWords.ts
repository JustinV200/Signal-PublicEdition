// What a source's row says, and why its switch can't go off. Pure.
import type { Catalog, CatalogSource, ModelSettings, SourceName } from "../../../api";
import type { MarkShape } from "../../../ui";

export const SHOWN_SOURCES: readonly SourceName[] = ["claude", "codex", "local"];
export const SOURCE_TITLES: Record<SourceName, string> = {
  claude: "Claude",
  codex: "Codex",
  local: "Local",
};
export const LAST_ON = "It's the only source that's on and can run, so it can't be turned off.";
export const CANT_TELL =
  "The sessions daemon isn't answering, so Signal can't tell whether another source could run.";
export const NETWORK_WARNING_START = "This model server is open";

export interface SourceLine {
  shape: MarkShape;
  words: string;
}

/** Installed here and not known to be signed out. A server that isn't running still counts. */
export const canRun = (source: CatalogSource): boolean =>
  source.isInstalled && source.isSignedIn !== false;

/** `http://127.0.0.1:1234/v1` as `127.0.0.1:1234`. */
export const shownAddress = (url: string): string =>
  url.replace(/^http:\/\//, "").replace(/(\/v1)?\/?$/, "");

export function claudeLine(source: CatalogSource, isOn: boolean): SourceLine {
  if (!source.isInstalled) return { shape: "cross", words: "Not installed." };
  if (!isOn)
    return {
      shape: "square",
      words: "Off. Agents already running on Claude keep going, but can't start on it again.",
    };
  if (source.isSignedIn === false)
    return {
      shape: "cross",
      words: "Not signed in. Run `claude` in a terminal and sign in, then press Check again.",
    };
  return {
    shape: "disc",
    words: source.isSignedIn ? "Signed in." : "Installed. Sign-in isn't checked here.",
  };
}

/** The daemon's `problem` carries the sign-in line: it names the folder to sign in to. */
export function codexLine(source: CatalogSource, isOn: boolean): SourceLine {
  if (!source.isInstalled) return { shape: "cross", words: source.problem ?? "Not installed." };
  if (source.problem) return { shape: "cross", words: source.problem };
  if (!isOn) return { shape: "square", words: "Off." };
  return {
    shape: "disc",
    words: source.isSignedIn ? "Signed in." : "Installed. Sign-in isn't checked here.",
  };
}

export function localLine(source: CatalogSource, isOn: boolean, address: string): SourceLine {
  if (!source.isInstalled)
    return { shape: "cross", words: source.problem ?? "Local agents can't run here." };
  if (source.problem) {
    const next = source.server === null ? " Start your model server, then press Check again." : "";
    return { shape: "cross", words: source.problem + next };
  }
  const { models } = source;
  const count = `${models.length} model${models.length === 1 ? "" : "s"} at ${address}`;
  if (!isOn) return { shape: "square", words: `Off. ${count}, if you turn it on.` };
  const loaded = models.filter((model) => model.isLoaded);
  if (loaded.length > 0) {
    const names = loaded.map((model) => model.label.replace(/, local$/, ""));
    return { shape: "disc", words: `${count}. Loaded now: ${names.join(", ")}.` };
  }
  if (models.every((model) => model.isLoaded === false))
    return {
      shape: "ring",
      words: `${count}, none loaded. Signal won't load one by itself. Pick one for an agent and it loads then, so the first reply is slow.`,
    };
  return { shape: "disc", words: `${count}.` };
}

/**
 * Why `name`'s switch can't be turned off now, or null when it can (turning one on always
 * can). `catalog` null means the daemon hasn't said what could run.
 */
export function offReason(
  name: SourceName,
  settings: ModelSettings,
  catalog: Catalog | null,
): string | null {
  if (!settings.sources[name]) return null;
  if (!catalog) return CANT_TELL;
  const runs = (source: string) => catalog.sources.some((s) => s.source === source && canRun(s));
  const others = SHOWN_SOURCES.filter((other) => other !== name && settings.sources[other]);
  if (others.some(runs)) return null;
  return runs(name) || others.length === 0 ? LAST_ON : null;
}

export function claudeOffQuestion(hasMain: boolean, managers: number): string {
  const many = `${managers} manager${managers === 1 ? "" : "s"}`;
  const who = [hasMain && "Main", managers > 0 && many].filter(Boolean).join(" and ");
  const run = hasMain && managers === 0 ? "runs" : managers === 1 && !hasMain ? "runs" : "run";
  const keeps = who
    ? `${who} ${run} on it. They keep going, but can't start on Claude again until it's back on.`
    : "Nothing can start on it again until it's back on.";
  return `Turn Claude off? ${keeps}`;
}
