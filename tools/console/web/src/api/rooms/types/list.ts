// The rooms list, the known people and the Advanced part (rooms contract part 6).
import type { Iso, Person, Role, RoomMode } from "./common";
import type { JoinStage } from "./join";

/** A total is chat + agent: mentions are already counted inside those two. */
export interface Unread {
  chat: number;
  agent: number;
  mentions: number;
  events: number;
}

export type Standing =
  | { state: "normal" }
  /** You left, or the daemon can't say that someone removed you. */
  | { state: "left" }
  | { state: "no_link"; lastSynced: Iso | null }
  | { state: "removed"; at: Iso | null }
  | { state: "ended"; at: Iso | null }
  | { state: "below_mode"; yourMode: RoomMode }
  /** The answer had no standing, or one this page doesn't know. */
  | { state: "unknown" };

export interface RoomRow {
  id: string;
  name: string;
  mode: RoomMode | null;
  role: Role | null;
  /** Members online and in total, you included; null when presence can't be read. */
  online: number | null;
  members: number | null;
  /** Null when the event feed can't be read: show no count, never 0. */
  unread: Unread | null;
  /** Requests waiting on your vote. This and the next two are null when they couldn't be
   *  checked (Amendment 15): say so, never show none or off. */
  toVote: number | null;
  /** Agent file shares waiting on your answer. */
  sharesWaiting: number | null;
  /** Room full auto is on for you. */
  fullAuto: boolean | null;
  standing: Standing;
  lastActivity: Iso | null;
  /** Fields whose read failed: their value here claims nothing. A `standing` named is `unknown`. */
  unchecked: (
    | "mode"
    | "role"
    | "online"
    | "members"
    | "unread"
    | "toVote"
    | "sharesWaiting"
    | "fullAuto"
    | "standing"
    | "lastActivity"
  )[];
}

export interface DmRow {
  id: string;
  person: Person;
  /** `unknown`: a state this page doesn't know. */
  state: "waiting" | "open" | "ended" | "unknown";
  /** Null unless the message is open and presence could be read. */
  online: boolean | null;
  lastSeen: Iso | null;
  unread: Unread | null;
  /** The folder is shared: on once both said yes. */
  folder: boolean;
  you: boolean;
  them: boolean;
  /** The folder's path on this PC; null until it is made. */
  filesFolder: string | null;
  blocked: boolean;
  /** Earlier conversations with this person, newest first. */
  older: string[];
  /** Set on an earlier conversation's head: the id of the one that is current. */
  current?: string;
}

/** Someone in a room you share asking to message you. */
export interface DmRequest {
  person: Person;
  room: { id: string; name: string };
  at: Iso;
}

export interface InviteRow {
  invite: string;
  room: string;
  roomName: string;
  mode: RoomMode | null;
  inviter: Person;
  expiresAt: Iso;
}

export interface JoiningRow {
  room: string;
  name: string;
  /** Null when it couldn't be checked. */
  stage: JoinStage | null;
  votesLeft: number | null;
  unchecked: ("stage" | "votesLeft")[];
}

/** GET /api/rooms, and the provider's `view`. */
export interface RoomsListing {
  rooms: RoomRow[];
  dms: DmRow[];
  dmRequests: DmRequest[];
  /** False while this daemon has no direct messages. */
  dmsBuilt: boolean;
  invites: InviteRow[];
  joining: JoiningRow[];
  lastRoom: string | null;
  /** Summed over the rooms that could be checked. Null when that's 0 and one couldn't be, so a
   *  0 always means nobody is waiting. */
  toVote: number | null;
  unread: number;
  /** `rooms`, `dms`, `dmRequests`, `invites`, `joining`: that list may be short, so what isn't
   *  in it isn't known to be gone. `toVote`, `unread`: the sum may be too low. */
  unchecked: ("rooms" | "dms" | "dmRequests" | "invites" | "joining" | "toVote" | "unread")[];
}

export interface RoomLink {
  name: string;
  path: "direct" | "relay" | null;
  relay: string | null;
  rttMs: number | null;
}

/** The provider's `advanced`. */
export interface RoomsAdvanced {
  keyFull: string;
  nodeId: string;
  roomsFolder: string | null;
  links: RoomLink[];
  /**
   * What couldn't be read: `links` (a short list doesn't mean nobody else is online) and
   * `roomsFolder` (its null doesn't mean there is no one folder).
   */
  unchecked: ("links" | "roomsFolder")[];
}

/** GET /api/rooms/settings. */
export interface RoomsSettings {
  relays: { mode: "public" | "public_then_custom" | "custom"; urls: string[] };
  sendTyping: boolean;
  sendReceipts: boolean;
  /** Remembered per install; null until the first consent. */
  email: { address: string; consentedAt: Iso } | null;
}

export interface KnownPerson extends Person {
  online: boolean | null;
  lastSeen: Iso | null;
  rooms: { id: string; name: string }[];
}

/** GET /api/rooms/tools: what the access picks choose from. */
export interface RoomTools {
  builtin: string[];
  servers: string[];
}
