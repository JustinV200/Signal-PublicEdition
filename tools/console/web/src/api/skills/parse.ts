// Boundary checks for the skills routes' replies: every server value is untrusted until
// it passes one. A list row that can't be read is dropped rather than shown half-made. A
// review's file row never is: the owner approves what the page shows, so it stays, in words,
// and the review is incomplete.
import { dictList, isDict, numberOrNull, stringOr } from "../parseFields";
import type { Dict } from "../parseFields";
import type { CatalogSkill, PendingImport, Review, ReviewDiff, ReviewFile } from "./types";

/** The usable rows of GET /api/skills; a row without a name is dropped. */
export function parseCatalog(raw: unknown): CatalogSkill[] {
  const rows: CatalogSkill[] = [];
  for (const row of dictList(isDict(raw) ? raw.skills : null)) {
    const name = stringOr(row.name, "");
    if (!name) continue;
    rows.push({
      name,
      description: stringOr(row.description, ""),
      summary: stringOr(row.summary, ""),
      summaryFromDescription: row.summaryFromDescription === true,
      source: stringOr(row.source, ""),
      path: stringOr(row.path, ""),
      valid: row.valid !== false,
      unique: row.unique !== false,
      problem: stringOr(row.problem, ""),
    });
  }
  return rows;
}

/** The usable rows of GET /api/skills/pending; a row without a name is dropped. */
export function parsePending(raw: unknown): PendingImport[] {
  const rows: PendingImport[] = [];
  for (const row of dictList(isDict(raw) ? raw.pending : null)) {
    const name = stringOr(row.name, "");
    if (!name) continue;
    rows.push({
      name,
      source: stringOr(row.source, ""),
      importedAt: numberOrNull(row.importedAt),
      problem: stringOr(row.problem, ""),
    });
  }
  return rows;
}

function strings(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

/** A row with everything the page shows and Approve depends on. */
function isUsableFile(row: unknown): row is Dict {
  return (
    isDict(row) &&
    Boolean(stringOr(row.path, "")) &&
    numberOrNull(row.size) !== null &&
    Boolean(stringOr(row.sha256, "")) &&
    (row.binary === true || (row.binary === false && typeof row.text === "string"))
  );
}

function parseFile(raw: unknown): ReviewFile {
  const row: Dict = isDict(raw) ? raw : {};
  const isUsable = isUsableFile(raw);
  const binary = !isUsable || row.binary === true;
  return {
    path: stringOr(row.path, ""),
    size: numberOrNull(row.size) ?? 0,
    sha256: stringOr(row.sha256, ""),
    binary,
    text: binary ? null : stringOr(row.text, null),
    note: isUsable ? stringOr(row.note, null) : "this file can't be shown",
  };
}

/** A list of the diff that is there, and whose every entry can be read. */
function isWholeList(value: unknown, canRead: (entry: unknown) => boolean): boolean {
  return Array.isArray(value) && value.every(canRead);
}

const isChangedRow = (entry: unknown) => isDict(entry) && Boolean(stringOr(entry.path, ""));

interface ParsedDiff {
  diff: ReviewDiff | null;
  diffError: string;
  isWhole: boolean;
}

/**
 * The diff, and whether all of it could be read. The server always says `null`, words for why
 * it couldn't compare, or all three lists; anything else could show a changed file as `same`
 * or a replace as a first install. An added or changed path has to be one of `paths`.
 */
function parseDiff(raw: unknown, paths: ReadonlySet<string>): ParsedDiff {
  if (raw === null) return { diff: null, diffError: "", isWhole: true };
  const odd = { diff: null, diffError: "", isWhole: false };
  if (!isDict(raw)) return odd;
  if (raw.error !== undefined) {
    const words = stringOr(raw.error, "");
    return words.trim() ? { diff: null, diffError: words, isWhole: true } : odd;
  }
  const isFile = (entry: unknown) => typeof entry === "string" && paths.has(entry);
  const changed = dictList(raw.changed)
    .filter(isChangedRow)
    .map((row) => ({
      path: String(row.path),
      diff: stringOr(row.diff, ""),
      note: stringOr(row.note, ""),
    }));
  return {
    diff: { added: strings(raw.added), removed: strings(raw.removed), changed },
    diffError: "",
    isWhole:
      isWholeList(raw.added, isFile) &&
      isWholeList(raw.removed, (entry) => typeof entry === "string") &&
      isWholeList(raw.changed, (row) => isChangedRow(row) && isFile((row as Dict).path)),
  };
}

/** A review reply, or null when it lacks a name. An incomplete one has a blank digest. */
export function parseReview(raw: unknown): Review | null {
  if (!isDict(raw)) return null;
  const name = stringOr(raw.name, "");
  if (!name) return null;
  const rows: unknown[] = Array.isArray(raw.files) ? raw.files : [];
  const files = rows.map(parseFile);
  // Complete means: every row the server counted is here and usable. No files list at all
  // gives no rows, which only a `fileCount` of 0 would match.
  const { isWhole, ...diff } = parseDiff(raw.diff, new Set(files.map((file) => file.path)));
  const isComplete =
    isWhole &&
    Array.isArray(raw.files) &&
    rows.every(isUsableFile) &&
    raw.fileCount === rows.length;
  return {
    name,
    source: stringOr(raw.source, ""),
    digest: isComplete ? stringOr(raw.digest, "") : "",
    fileCount: numberOrNull(raw.fileCount) ?? files.length,
    totalBytes: numberOrNull(raw.totalBytes) ?? 0,
    files,
    ...diff,
  };
}
