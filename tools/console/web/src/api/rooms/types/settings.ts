// The room agent, files, room skills, settings and member reports (rooms contract part 6).
import type { Review, ReviewFile } from "../../skills";
import type { Iso, NamedKey, Person, ReportTick, RoomMode } from "./common";
import type { WorkingAsk } from "./thread";

export interface RoomAccess {
  toolPicks: string[];
  fullAuto: boolean;
  /** Null: never chosen. */
  contribute: boolean | null;
  /** Whether running others' asks is in effect now; null when the daemon doesn't say. */
  contributing: boolean | null;
}

export interface Payer {
  runsOn: "asker" | "owner" | "member";
  /** Set only when runsOn is "member" (a manager or the owner). */
  member: string | null;
  include: string[];
  exclude: string[];
}

export interface AgentPart {
  enabled: boolean;
  model: string | null;
  payer: Payer | null;
  asks: WorkingAsk[];
  /** Thread budget used, 0 to 100: word it as the thread, never context. */
  threadPct: number | null;
  lastCompact: Iso | null;
  lastClear: Iso | null;
  lastError: string | null;
  access: RoomAccess;
}

export interface RoomFile {
  path: string;
  size: number;
  author: NamedKey;
  /** The sharing agent's label; null when a person added it. */
  agent: string | null;
  version: string;
  state: "synced" | "syncing" | "waiting";
  /** Bytes here so far; only while syncing. */
  done: number | null;
  syncedAt: Iso | null;
  /** Open is refused; Show in folder only. */
  executable: boolean;
  conflict: boolean;
  note: string | null;
}

export interface FilesPart {
  rows: RoomFile[];
  lastSynced: Iso | null;
  folder: string | null;
  /** Many files left your folder and their deletes wait for you; null when none do. */
  heldDeletes: HeldDeletes | null;
  /**
   * What couldn't be read: `rows` (some are missing), `folder` and `heldDeletes` (its null
   * doesn't mean none).
   */
  unchecked: ("rows" | "folder" | "heldDeletes")[];
}

export interface HeldDeletes {
  count: number;
  /** Up to 20 untrusted paths. */
  sample: string[];
}

export interface RoomSkill {
  name: string;
  digest: string;
  description: string;
  fileCount: number;
  totalBytes: number;
  state: "approved" | "auto_approved" | "changed" | "not_approved";
  problem: string | null;
}

export interface RoomSkillsPart {
  available: boolean;
  reason: string | null;
  autoApprove: boolean;
  skills: RoomSkill[];
  /** `skills`: some are missing. */
  unchecked: "skills"[];
}

/**
 * A room skill's files, as the import review reads them. An incomplete one keeps every row (a
 * blank path included) and has `digest: ""`: show it, never offer to approve it.
 */
export interface RoomSkillReview extends Review {
  files: (ReviewFile & { note: string | null })[];
}

export interface MemberRelay {
  on: boolean;
  running: boolean;
  url: string | null;
  clients: number;
  reached: boolean;
  error: string | null;
  /** Null until the daemon has caps (U32). */
  usage: { usedBytes: number; monthlyBytes: number; spent: boolean } | null;
}

export interface RelayLimits {
  bytesPerSec: number;
  monthlyBytes: number;
  newConnsPerMin: number;
}

export interface ReportOptIn {
  ticked: ReportTick[];
  files: { name: string; size: number }[];
  information: string | null;
  scripts: { name: string; about: string | null }[];
  /** Ticked, but too big to send. */
  tooBig: boolean;
  /** The first report is still being collected. */
  collecting: boolean;
}

export interface SettingsPart {
  mode: RoomMode;
  name: string;
  model: string | null;
  payer: Payer | null;
  access: RoomAccess | null;
  optIn: ReportOptIn | null;
  email: string | null;
  relay: MemberRelay | null;
  relayLimits: RelayLimits;
  fileSharing: "on" | "ask" | "off" | null;
  unchecked: ("payer" | "access" | "optIn" | "relay" | "fileSharing")[];
}

export interface MemberReport {
  person: Person;
  at: Iso;
  tools: { id: string; name: string; shared: boolean }[];
  computer: {
    os: string | null;
    cpu: string | null;
    cores: number | null;
    ramGb: number | null;
    gpus: { name: string; vramGb: number | null }[];
    diskGb: number | null;
    diskFreeGb: number | null;
  };
  claude: { plan: string | null; fiveHourLeftPct: number | null; weeklyLeftPct: number | null };
  skills: string[];
  mcpServers: string[];
}
