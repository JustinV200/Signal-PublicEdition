// Parses the Browser provider's JSON (`view`, `advanced`) at the page's boundary. Every field is
// untrusted until it passes a check here; anything odd reads as empty, never as a throw.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";
import { stringList } from "../shared";
import { parseRulesRead } from "./rules/model/rulesModel";
import type { RulesRead } from "./rules/model/rulesModel";

/** One saved download: only its name, size and time (nothing is opened). */
export interface DownloadFile {
  name: string;
  bytes: number;
  modified: string | null;
}

/** The page's `view`. */
export interface BrowserView {
  check: { isOk: boolean; words: string; fix: string | null };
  /** The desktop profile's `browser-rules show`; null when it couldn't be read. */
  rules: RulesRead | null;
  downloads: {
    /** Null when browser.toml can't be read. */
    isEnabled: boolean | null;
    folder: string;
    total: number;
    files: DownloadFile[];
  };
  /** The saved sign-ins file's size and time only; null when it isn't there. */
  cookies: { bytes: number; modified: string | null } | null;
}

/** One browser profile folder. */
export interface ProfileFolder {
  folder: string;
  use: string;
  isPresent: boolean;
}

/** The page's `advanced` data. */
export interface BrowserAdvancedData {
  duo: { isVoiceHeadsUp: boolean; siteNames: [string, string][]; codeRelaySites: string[] } | null;
  profiles: ProfileFolder[];
  cookieFile: string;
  /** The sign-ins file's size and time only; null when it isn't there. */
  cookies: { bytes: number; modified: string | null } | null;
  docker: {
    isConfigPresent: boolean;
    image: string;
    builtAt: string | null;
    detail: string | null;
  };
  configFile: string;
  downloadsFolder: string;
}

function parseDownloads(value: unknown): BrowserView["downloads"] {
  const raw = isDict(value) ? value : {};
  const files = dictList(raw.files)
    .filter((row) => typeof row.name === "string" && row.name !== "")
    .map((row) => ({
      name: stringOr(row.name, ""),
      bytes: numberOrNull(row.bytes) ?? 0,
      modified: stringOr(row.modified, null),
    }));
  return {
    isEnabled: typeof raw.enabled === "boolean" ? raw.enabled : null,
    folder: stringOr(raw.folder, ""),
    total: numberOrNull(raw.total) ?? files.length,
    files,
  };
}

function parseCookies(value: unknown): BrowserView["cookies"] {
  if (!isDict(value)) return null;
  return { bytes: numberOrNull(value.bytes) ?? 0, modified: stringOr(value.modified, null) };
}

/** The `view` JSON; null when it isn't the expected object. */
export function parseBrowserView(raw: unknown): BrowserView | null {
  if (!isDict(raw) || !isDict(raw.check)) return null;
  const { cookies } = raw;
  return {
    check: {
      isOk: raw.check.ok === true,
      words: stringOr(raw.check.words, ""),
      fix: stringOr(raw.check.fix, null),
    },
    rules: parseRulesRead(raw.rules),
    downloads: parseDownloads(raw.downloads),
    cookies: parseCookies(cookies),
  };
}

function parseDuo(value: unknown): BrowserAdvancedData["duo"] {
  if (!isDict(value)) return null;
  const names = isDict(value.site_names) ? Object.entries(value.site_names) : [];
  return {
    isVoiceHeadsUp: value.voice_heads_up === true,
    siteNames: names.filter((pair): pair is [string, string] => typeof pair[1] === "string"),
    codeRelaySites: stringList(value.code_relay_sites),
  };
}

/** The `advanced` JSON; null when it isn't an object. */
export function parseBrowserAdvanced(raw: unknown): BrowserAdvancedData | null {
  if (!isDict(raw)) return null;
  const docker = isDict(raw.docker) ? raw.docker : {};
  return {
    duo: parseDuo(raw.duo),
    profiles: dictList(raw.profiles).map((row) => ({
      folder: stringOr(row.folder, ""),
      use: stringOr(row.use, ""),
      isPresent: row.present === true,
    })),
    cookieFile: stringOr(raw.cookie_file, ""),
    cookies: parseCookies(raw.cookies),
    docker: {
      isConfigPresent: docker.config_present === true,
      image: stringOr(docker.image, "unknown"),
      builtAt: stringOr(docker.built_at, null),
      detail: stringOr(docker.detail, null),
    },
    configFile: stringOr(raw.config_file, ""),
    downloadsFolder: stringOr(raw.downloads_folder, ""),
  };
}
