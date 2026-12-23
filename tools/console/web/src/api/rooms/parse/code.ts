// The Code tab part and waiting shares.
import { isDict, numberOrNull } from "../../parseFields";
import type { Dict } from "../../parseFields";
import type {
  CodePart,
  CodeWarning,
  CodeWork,
  LinkedRepo,
  ShareReview,
  ShareWhy,
  WaitingShare,
} from "../types";
import { maybeNamedKey } from "./common";
import {
  count,
  dict,
  flag,
  flagOrNull,
  oneOf,
  required,
  rows,
  strings,
  stringsOrNull,
  text,
  textOrNull,
  unchecked,
} from "./fields";
import { roomFile } from "./settings";

const WHYS: readonly ShareWhy[] = [
  "setting",
  "kept out of git",
  "filtered by git",
  "large",
  "many",
];

export function linkedRepo(row: Dict): LinkedRepo | null {
  const id = text(row.id);
  if (!id) return null;
  const rules = dict(row.rules);
  return {
    id,
    name: text(row.name),
    path: text(row.path),
    remote: text(row.remote),
    alsoLinkedBy: stringsOrNull(row.alsoLinkedBy),
    shared: flagOrNull(row.shared),
    rules: {
      branches: stringsOrNull(rules.branches),
      folders: stringsOrNull(rules.folders),
      exclude: strings(rules.exclude),
      builtinExclude: strings(rules.builtinExclude),
    },
  };
}

function warning(row: Dict): CodeWarning | null {
  const repo = text(row.repo);
  if (!repo) return null;
  return {
    kind: oneOf(row.kind, ["overlap", "conflict"], "conflict"),
    repo,
    branch: textOrNull(row.branch),
    who: maybeNamedKey(row.who),
    paths: strings(row.paths),
    text: text(row.text),
    morePaths: flag(row.morePaths),
  };
}

function work(value: unknown): CodeWork | null {
  if (!isDict(value)) return null;
  return {
    mine: rows(value.mine, (row) =>
      text(row.repo)
        ? {
            repo: text(row.repo),
            at: textOrNull(row.at),
            nextAt: textOrNull(row.nextAt),
            files: count(row.files),
            skipped: textOrNull(row.skipped),
          }
        : null,
    ),
    peers: rows(value.peers, (row) => {
      const who = maybeNamedKey(row.who);
      if (!who || !text(row.repo)) return null;
      const files = numberOrNull(row.files) ?? 0;
      return { who, repo: text(row.repo), at: text(row.at), files, ref: text(row.ref) };
    }),
    intents: rows(value.intents, (row) => {
      const who = maybeNamedKey(row.who);
      if (!who || !text(row.repo)) return null;
      return {
        who,
        repo: text(row.repo),
        branch: text(row.branch),
        paths: strings(row.paths),
        task: text(row.task),
        since: text(row.since),
      };
    }),
  };
}

export function codePart(raw: unknown): CodePart {
  return required(raw, (body) => ({
    repos: rows(body.repos, linkedRepo),
    work: work(body.work),
    warnings: rows(body.warnings, warning),
    sharedFiles: rows(body.sharedFiles, roomFile),
    unchecked: unchecked(body.unchecked, ["work", "warnings", "sharedFiles"]),
  }));
}

export function waitingShare(row: Dict): WaitingShare | null {
  const id = text(row.id);
  if (!id) return null;
  return {
    id,
    name: text(row.name),
    source: text(row.source),
    repo: text(row.repo),
    branch: text(row.branch),
    agent: text(row.agent),
    size: count(row.size),
    why: oneOf(row.why, WHYS, "unknown"),
    askedAt: text(row.askedAt),
  };
}

/** A share's review; without its sha256 it can't be approved, so it is rejected. */
export function shareReview(row: Dict): ShareReview | null {
  const share = waitingShare(row);
  const sha256 = text(row.sha256);
  return share && sha256 ? { ...share, sha256, text: textOrNull(row.text) } : null;
}
