// One room: the head, the members and history parts, and the detail reply
// (rooms contract part 6).
import type { PagePart } from "../../toolpages";
import type { Grant, Iso, Person, Power, Role, RoomMode } from "./common";
import type { CodePart, WaitingShare } from "./code";
import type { JoinCode, JoinRequest, Suggestion } from "./join";
import type { DmRow, Standing } from "./list";
import type { AgentPart, FilesPart, MemberReport, RoomSkillsPart, SettingsPart } from "./settings";

export interface RoomCan {
  invite: boolean;
  kickMembers: boolean;
  kickManagers: boolean;
  promoteDemote: boolean;
  grants: boolean;
  powers: boolean;
  settings: boolean;
  mode: boolean;
  end: boolean;
  transfer: boolean;
  clear: boolean;
}

export interface RoomHead {
  id: string;
  name: string;
  kind: "room" | "dm";
  mode: RoomMode;
  yourMode: RoomMode;
  you: { key: string; role: Role | null; canAct: RoomCan };
  online: number | null;
  memberCount: number;
  lastSynced: Iso | null;
  syncing: boolean;
  /** Null when it couldn't be checked, as for `requests` and `sharesWaiting` (Amendment 15). */
  fullAuto: boolean | null;
  standing: Standing;
  /** The stack: cards in this order. */
  requests: JoinRequest[] | null;
  suggestions: Suggestion[];
  optInNeeded: boolean;
  /** You're a new owner and haven't saved the code. */
  recoveryCodeWaiting: boolean;
  sharesWaiting: number | null;
  /** Absolute path; null when unknown and always on the phone. */
  folder: string | null;
  /** A direct message's row; null for a room. */
  dm: DmRow | null;
  /** Fields whose read failed: their value here claims nothing. */
  unchecked: (
    | "online"
    | "lastSynced"
    | "syncing"
    | "fullAuto"
    | "standing"
    | "requests"
    | "suggestions"
    | "sharesWaiting"
    | "folder"
  )[];
}

export interface Member extends Person {
  you: boolean;
  online: boolean | null;
  lastSeen: Iso | null;
  grants: Grant[];
  powers: Power[];
  /** Null when it couldn't be read. */
  mode: RoomMode | null;
  optedIn: boolean;
  /** "still Read-only (hasn't opted in)"; null when opted in. */
  optInText: string | null;
}

export interface MembersPart {
  members: Member[];
  /** Null when the requests couldn't be loaded. */
  pending: JoinRequest[] | null;
  kicked: Person[];
  /** `online`: the rows' `online` and `lastSeen`. */
  unchecked: ("online" | "pending")[];
}
export interface HistoryPart {
  rows: HistoryRow[];
  /** Entries not shown; null when there may be some and nobody counted them. */
  leftOut: number | null;
}

export interface HistoryRow {
  id: string;
  at: Iso;
  by: Person;
  op: string;
  words: string;
  dropped: string | null;
}

export interface RoomDetail {
  head: RoomHead;
  members?: PagePart<MembersPart>;
  codes?: PagePart<{ codes: JoinCode[] }>;
  history?: PagePart<HistoryPart>;
  files?: PagePart<FilesPart>;
  agent?: PagePart<AgentPart>;
  skills?: PagePart<RoomSkillsPart>;
  settings?: PagePart<SettingsPart>;
  reports?: PagePart<{ reports: MemberReport[]; unchecked: "reports"[] }>;
  code?: PagePart<CodePart>;
  shares?: PagePart<{ shares: WaitingShare[] }>;
}
export type RoomPartName = keyof RoomDetail;
