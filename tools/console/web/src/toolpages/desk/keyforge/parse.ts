// Parses the KeyForge provider's JSON (`view`, `advanced`) at the page's boundary. Every field
// is untrusted until it passes a check here; anything odd reads as empty, never as a throw.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";

/** The two files the model needs; a null size means the file isn't there. */
export interface ModelFiles {
  checkpoint: number | null;
  stats: number | null;
}

/** One adapter or output CSV. */
export interface KeyforgeFile {
  name: string;
  bytes: number;
  modified: string | null;
  /** A CSV's row count (lines less the header); null when not counted. */
  rows: number | null;
}

/** The page's `view`. */
export interface KeyforgeView {
  check: { isOk: boolean; words: string; fix: string | null };
  modelDir: string;
  usersDir: string;
  modelFiles: ModelFiles;
  isTokenizerCached: boolean;
  adapters: KeyforgeFile[];
  output: { dir: string; total: number; files: KeyforgeFile[] };
}

/** The page's `advanced` data. */
export interface KeyforgeAdvancedData {
  outputDir: string;
  configFile: string;
  isConfigPresent: boolean;
}

function parseFiles(value: unknown): KeyforgeFile[] {
  return dictList(value)
    .filter((row) => typeof row.name === "string" && row.name !== "")
    .map((row) => ({
      name: stringOr(row.name, ""),
      bytes: numberOrNull(row.bytes) ?? 0,
      modified: stringOr(row.modified, null),
      rows: numberOrNull(row.rows),
    }));
}

/** The `view` JSON; null when it isn't the expected object. */
export function parseKeyforgeView(raw: unknown): KeyforgeView | null {
  if (!isDict(raw) || !isDict(raw.check)) return null;
  const files = isDict(raw.model_files) ? raw.model_files : {};
  const output = isDict(raw.output) ? raw.output : {};
  const outputFiles = parseFiles(output.files);
  return {
    check: {
      isOk: raw.check.ok === true,
      words: stringOr(raw.check.words, ""),
      fix: stringOr(raw.check.fix, null),
    },
    modelDir: stringOr(raw.model_dir, ""),
    usersDir: stringOr(raw.users_dir, ""),
    modelFiles: {
      checkpoint: numberOrNull(files["best_model.pt"]),
      stats: numberOrNull(files["cont_stats.json"]),
    },
    isTokenizerCached: raw.tokenizer_cached === true,
    adapters: parseFiles(raw.adapters),
    output: {
      dir: stringOr(output.dir, ""),
      total: numberOrNull(output.total) ?? outputFiles.length,
      files: outputFiles,
    },
  };
}

/** The `advanced` JSON; null when it isn't an object. */
export function parseKeyforgeAdvanced(raw: unknown): KeyforgeAdvancedData | null {
  if (!isDict(raw)) return null;
  return {
    outputDir: stringOr(raw.output_dir, ""),
    configFile: stringOr(raw.config_file, ""),
    isConfigPresent: raw.config_present === true,
  };
}
