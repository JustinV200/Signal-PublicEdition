// Shapes of the skills routes' replies (console c02a, c02b, c05), as the page reads them.

/** One row of GET /api/skills. `source` is `repo`, `user` or `plugin <id>`. */
export interface CatalogSkill {
  name: string;
  description: string;
  /** One plain sentence on what the skill does; "" when it has none. */
  summary: string;
  /** True when `summary` is the description's first sentence, not a written line. */
  summaryFromDescription: boolean;
  source: string;
  path: string;
  valid: boolean;
  unique: boolean;
  /** Words about why it is invalid or not unique; "" when none. */
  problem: string;
  /** The tool that installed it (setup's tool skills), e.g. `Projector whiteboard`; empty or absent otherwise. */
  installedWith?: string;
}

/** One import waiting for approval (GET /api/skills/pending). */
export interface PendingImport {
  name: string;
  /** `folder <path>` or `git <url>`; "" for an unreadable record. */
  source: string;
  importedAt: number | null;
  /** Why the record can't be read; "" when it can. */
  problem: string;
}

export interface ReviewFile {
  path: string;
  size: number;
  sha256: string;
  binary: boolean;
  /** The whole file; null for a binary one. */
  text: string | null;
  /** Why the text isn't there, in words; absent or null otherwise. */
  note?: string | null;
}

/** What a re-import changes against the installed copy. */
export interface ReviewDiff {
  added: string[];
  removed: string[];
  /** `note` says why there is no diff (too long to compare, or a binary copy); "" otherwise. */
  changed: { path: string; diff: string; note?: string }[];
}

/** POST /api/skills/review: every file in full, plus the snapshot's digest. */
export interface Review {
  name: string;
  source: string;
  /** "" when the review is incomplete: it can't be approved. */
  digest: string;
  fileCount: number;
  totalBytes: number;
  files: ReviewFile[];
  /** Null for a first import (or when `diffError` is set). */
  diff: ReviewDiff | null;
  /** The server's words when it couldn't diff; "" when it could. */
  diffError: string;
}

export interface ImportRequest {
  kind: "folder" | "git";
  source: string;
  name?: string;
  replace?: boolean;
}

/** A taken name: `canReplace` is the server's say on whether Replace is allowed. */
export interface Clash {
  name: string;
  canReplace: boolean;
}

export type ImportResult =
  | { kind: "imported"; name: string }
  | { kind: "clash"; reason: string; clash: Clash }
  | { kind: "refused"; reason: string };

export type ReviewResult = { kind: "review"; review: Review } | { kind: "refused"; reason: string };

export type ApproveResult =
  | { kind: "installed"; name: string }
  | { kind: "notInstalled"; reason: string }
  | { kind: "changed"; review: Review }
  | { kind: "refused"; reason: string };
