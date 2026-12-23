// The Code tab and waiting agent shares (rooms contract part 6).
import type { Iso, NamedKey } from "./common";
import type { RoomFile } from "./settings";

export interface LinkedRepo {
  id: string;
  name: string;
  path: string;
  remote: string;
  alsoLinkedBy: string[] | null;
  /** Null when not known. */
  shared: boolean | null;
  rules: {
    /** Null: every branch / the whole repo. */
    branches: string[] | null;
    folders: string[] | null;
    exclude: string[];
    builtinExclude: string[];
  };
}

export interface CodeWarning {
  kind: "overlap" | "conflict";
  repo: string;
  branch: string | null;
  /** Null means main. */
  who: NamedKey | null;
  paths: string[];
  text: string;
  /** The paths were cut, so no count of them is true. */
  morePaths: boolean;
}

export interface CodeWork {
  mine: {
    repo: string;
    at: Iso | null;
    nextAt: Iso | null;
    files: number;
    skipped: string | null;
  }[];
  peers: { who: NamedKey; repo: string; at: Iso; files: number; ref: string }[];
  intents: {
    who: NamedKey;
    repo: string;
    branch: string;
    paths: string[];
    task: string;
    since: Iso;
  }[];
}

export interface CodePart {
  repos: LinkedRepo[];
  /** Null until the daemon has /code/work. */
  work: CodeWork | null;
  warnings: CodeWarning[];
  sharedFiles: RoomFile[];
  /** Fields whose read failed, so their empty value doesn't mean "none". */
  unchecked: ("work" | "warnings" | "sharedFiles")[];
}

export type ShareWhy =
  "setting" | "kept out of git" | "filtered by git" | "large" | "many" | "unknown";

export interface WaitingShare {
  id: string;
  name: string;
  source: string;
  repo: string;
  branch: string;
  agent: string;
  size: number;
  why: ShareWhy;
  askedAt: Iso;
}

export interface ShareReview extends WaitingShare {
  sha256: string;
  /** The whole file, or null when it isn't text or is over 512 KiB: offer it as a file. */
  text: string | null;
}
