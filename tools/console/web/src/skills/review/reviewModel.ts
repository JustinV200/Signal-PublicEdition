// The review screen's pure rules (ds2 3.2, 3.3): the file rows (with a re-import's change
// words), how a name and a hidden character count read, why Approve is off, what changed
// since the review, which view a file's block is on, the Approve label, and what Approve
// sends and each of its replies turns the screen into.
// Nothing here touches the DOM.
import { formatSize, visiblePath } from "../../ui";
import type { ApproveResult, Review, ReviewFile } from "../../api";
import type { Drawn } from "./code/codeText";
import type { Reading } from "./reading/readReview";

/** How many characters of a hash show; the whole hash is the tooltip. */
const SHORT_HASH = 12;
const MAIN_FILE = "SKILL.md";
/** How much of one name or path is drawn; a real one is far shorter. */
const NAME_CHARS = 1000;

/** The first 12 characters of a hash. */
export function shortHash(hash: string): string {
  return hash.slice(0, SHORT_HASH);
}

/**
 * A path, name or source as the page shows it: hidden characters marked, never blank, and
 * only its first characters when it is very long, with `more` saying how many are left.
 */
export function cutName(
  text: string,
  blank = "(a file whose name can't be shown)",
): { shown: string; more: string } {
  if (!text) return { shown: blank, more: "" };
  if (text.length <= NAME_CHARS) return { shown: visiblePath(text), more: "" };
  // Back off so the cut doesn't split a surrogate pair or a character from its marks.
  let end = NAME_CHARS;
  while (end > NAME_CHARS - 8 && /^[\p{M}\uDC00-\uDFFF]/u.test(text.slice(end, end + 2))) end -= 1;
  const left = text.length - end;
  const noun = left === 1 ? "character" : "characters";
  return {
    shown: visiblePath(text.slice(0, end)),
    more: `(goes on: ${left.toLocaleString("en-US")} more ${noun})`,
  };
}

/** `cutName` as one string, for a sentence or a button. */
export function pathWords(path: string): string {
  const { shown, more } = cutName(path);
  return more ? `${shown} ${more}` : shown;
}

/** `! 3 hidden characters, 1 of them a line break`; "" when nothing is hidden. */
export function hiddenWords(hidden: number, breaks: number): string {
  if (!hidden) return "";
  const count = (value: number) => value.toLocaleString("en-US");
  const words = `! ${count(hidden)} hidden character${hidden === 1 ? "" : "s"}`;
  if (!breaks) return words;
  if (hidden === 1) return `${words}, a line break`;
  return `${words}, ${count(breaks)} of them ${breaks === 1 ? "a line break" : "line breaks"}`;
}

/** `4 files · 3.2 KB`. */
export function filesWords(review: Pick<Review, "fileCount" | "totalBytes">): string {
  const noun = review.fileCount === 1 ? "file" : "files";
  return `${review.fileCount} ${noun} · ${formatSize(review.totalBytes)}`;
}

export type FileChange = "" | "new" | "changed" | "same" | "removed";

/** One row of the file list: a file (or a removed path) and what a re-import did to it. */
export interface FileRowModel {
  path: string;
  file: ReviewFile | null;
  change: FileChange;
  /** A changed file's unified diff; "" otherwise. */
  diff: string;
  /** Why a changed file has no diff; "" otherwise. */
  diffNote: string;
}

/** `SKILL.md` first, then by path; with a re-import's diff, each file marked and removed paths last. */
export function fileRows(review: Review): FileRowModel[] {
  const { diff } = review;
  const files = [...review.files].sort(
    (a, b) =>
      Number(b.path === MAIN_FILE) - Number(a.path === MAIN_FILE) || a.path.localeCompare(b.path),
  );
  const rows = files.map((file): FileRowModel => {
    const changed = diff?.changed.find((entry) => entry.path === file.path);
    let change: FileChange = "";
    if (diff) change = diff.added.includes(file.path) ? "new" : changed ? "changed" : "same";
    const diffNote = changed?.note ?? "";
    return { path: file.path, file, change, diff: changed?.diff ?? "", diffNote };
  });
  const removed = (diff?.removed ?? []).map((path): FileRowModel => ({
    path,
    file: null,
    change: "removed",
    diff: "",
    diffNote: "",
  }));
  return [...rows, ...removed];
}

/** What the user asked a file's block for since the review was read. */
export interface Asked {
  /** They chose the whole file over the diff. */
  isWhole: boolean;
  diff?: Drawn;
  whole?: Drawn;
}

/**
 * Which view a file's block is on and what it has drawn of it; no drawing means the block is
 * closed. The first view from the reading counts only for the view it was made of.
 */
export function drawnFor(
  reading: { hasDiff: boolean; first: Drawn | null },
  asked: Asked,
): { view: "diff" | "whole"; drawn: Drawn | null } {
  const opensOn = reading.hasDiff ? "diff" : "whole";
  const view = asked.isWhole ? "whole" : opensOn;
  return { view, drawn: asked[view] ?? (view === opensOn ? reading.first : null) };
}

/** The text behind a view of a file's block. Only a click reads it. */
export function textFor(
  reading: { diffText: string | null; row: { file: ReviewFile | null } },
  view: "diff" | "whole",
): string {
  return view === "diff" ? (reading.diffText ?? "") : (reading.row.file?.text ?? "");
}

/** The paths that differ between two reviews of one import: changed, added or removed. */
export function changedSince(before: Review, after: Review): string[] {
  const hashes = new Map(before.files.map((file) => [file.path, file.sha256]));
  const paths = new Set<string>();
  for (const file of after.files) {
    if (hashes.get(file.path) !== file.sha256) paths.add(file.path);
    hashes.delete(file.path);
  }
  for (const path of hashes.keys()) paths.add(path);
  return [...paths].sort();
}

/** `Approve`, `Approve as <name>` after a rename, or `Approve and replace Yours: <name>` over an installed copy. */
export function approveLabel(review: Review, isRenamed: boolean): string {
  const name = pathWords(review.name);
  if (isRenamed) return `Approve as ${name}`;
  // An installed copy that couldn't be compared is replaced just the same.
  return review.diff || review.diffError ? `Approve and replace Yours: ${name}` : "Approve";
}

export const CHECKING_WORDS = "Checking for hidden characters…";
export const FAILED_WORDS =
  "These files couldn't be checked, so this skill can't be approved here.";

/** Why Approve is off, given the reading; undefined when it can be pressed. */
export function approveOff(reading: Reading | "failed" | null): string | undefined {
  if (reading === null) return CHECKING_WORDS;
  if (reading === "failed") return FAILED_WORDS;
  return reading.keys.kind === "blocked" ? reading.keys.off : undefined;
}

export type ApproveStatus =
  | { kind: "idle" }
  | { kind: "waiting" }
  | { kind: "installed"; name: string }
  | { kind: "failed"; line: string };

/**
 * Sends the approval of the review on screen; null, with nothing sent, for an incomplete one
 * (no digest), for one that replaced another and hasn't been read, and for the moment after
 * it is marked read.
 */
export function sendApproval<Reply>(
  view: ApproveView,
  send: (name: string, digest: string) => Promise<Reply>,
): Promise<Reply> | null {
  const { name, digest } = view.review;
  return digest && !view.isUnread && !view.isHeld ? send(name, digest) : null;
}

/** The line over the Approve bar's buttons: waiting on the desktop dialog, installed, or why not. */
export function statusLine(status: ApproveStatus, review: Review): string {
  switch (status.kind) {
    case "waiting":
      return `Check the dialog on this PC's desktop: it names this skill, its source, ${review.fileCount} files and the snapshot ${shortHash(review.digest)}…. Allow there installs; Deny or closing it installs nothing.`;
    case "installed":
      return `Installed into ~/.claude/skills/${status.name}/.`;
    case "failed":
      return status.line;
    case "idle":
      return "";
  }
}

/** What the review screen holds: the review on screen, how Approve went, and what changed under it. */
export interface ApproveView {
  review: Review;
  status: ApproveStatus;
  /** The paths that changed since the user opened the review; null before any change. */
  changed: string[] | null;
  /** The digest of the review before it changed; null before any change. */
  wasDigest: string | null;
  /** A `changed` reply swapped the review, and the owner hasn't said they've read it. */
  isUnread: boolean;
  /** The files were only just drawn or marked read: a burst of clicks can't also press what follows. */
  isHeld?: boolean;
}

/** How long Approve stays off after the files are drawn, or after "I've read the new review". */
export const READ_HOLD_MS = 1000;

/** The owner says they've read the review that replaced theirs. */
export function markRead(view: ApproveView): ApproveView {
  return { ...view, isUnread: false, isHeld: true };
}

const release = (view: ApproveView): ApproveView => ({ ...view, isHeld: false });

type SetView = (change: (view: ApproveView) => ApproveView) => void;

/** Ends the hold a moment from now. Returns the timer. */
export function releaseLater(set: SetView) {
  return setTimeout(() => set(release), READ_HOLD_MS);
}

/** Marks the review read and lets Approve work a moment later. Returns the timer. */
export function readAndHold(set: SetView) {
  set(markRead);
  return releaseLater(set);
}

/** The screen after a reply of Approve. A `changed` reply swaps in the fresh review. */
export function applyApproveResult(view: ApproveView, result: ApproveResult): ApproveView {
  switch (result.kind) {
    case "installed":
      return { ...view, status: { kind: "installed", name: result.name } };
    case "notInstalled":
      return {
        ...view,
        status: { kind: "failed", line: `${result.reason} It stays here as Not approved.` },
      };
    case "refused":
      return { ...view, status: { kind: "failed", line: `Not installed: ${result.reason}` } };
    case "changed":
      return {
        review: result.review,
        status: { kind: "idle" },
        changed: changedSince(view.review, result.review),
        wasDigest: view.review.digest,
        isUnread: true,
        // Held until the new files are drawn and have been up a moment.
        isHeld: true,
      };
  }
}
