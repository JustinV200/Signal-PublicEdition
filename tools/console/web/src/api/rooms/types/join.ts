// Joining a room, votes, codes and suggestions (rooms contract part 6).
import type { Iso, Person, RoomMode } from "./common";

export type JoinStage =
  | "summary"
  | "requested"
  | "syncing"
  | "denied"
  | "refused"
  | "confirm_again"
  | "joined"
  | "left"
  | "withdrawn"
  | "removed"
  | "ended"
  /** A stage the daemon or this page doesn't know. */
  | "unknown";

export interface JoinState {
  room: string;
  name: string;
  stage: JoinStage;
  /** The room's log has arrived, so the summary can be read. */
  ready: boolean;
  votes: { approved: Person[]; waitingOn: Person[] } | null;
  /** confirm_again: who is new since you looked. */
  newMembers: Person[];
  deniedBy: Person | null;
  /** The daemon's words for the stage. */
  text: string;
}

export interface RoomSummary {
  room: string;
  name: string;
  /** Owner, managers, then the rest. */
  members: Person[];
  mode: RoomMode;
  modeLine: string;
  allows: {
    sharedFolder: boolean;
    roomSkills: boolean;
    roomAgent: boolean;
    requestsToYourMain: boolean;
    codeWipSharing: boolean;
    intents: boolean;
  };
  /** Null until the daemon sends it. */
  model: string | null;
  payer: { runsOn: "asker" | "owner" | "member"; member: Person | null; text: string };
  joinReport: { automatic: string[]; optIn: string[] };
  ipNotice: string;
  /** Null outside Full trust. */
  fullTrustWarning: string[] | null;
  /** Send back unchanged as `summary`. Empty: this summary can't be used. The other fields
   * may then be stand-ins, so don't show them as facts. */
  hash: string;
}

/** GET summary: not readable yet (with the daemon's words), or the summary. */
export type SummaryRead = { ready: false; text: string } | { ready: true; summary: RoomSummary };

export interface JoinRequest {
  id: string;
  joiner: Person;
  via: "code" | "invite";
  at: Iso | null;
  codePublic: string | null;
  inviter: Person | null;
  approved: Person[];
  waitingOn: Person[];
  youCanVote: boolean;
  youCanOverride: boolean;
}

export interface JoinCode {
  id: string;
  author: Person;
  /** Null when the code was made on another PC. */
  publicPart: string | null;
  expiresAt: Iso;
  secondsLeft: number;
  uses: number | null;
  /** This PC holds the code open; null when not said. */
  openHere: boolean | null;
  /** Wrong tries so far (3 close it); null when not said. */
  failed: number | null;
}

export interface Suggestion {
  id: string;
  by: Person;
  invitee: Person;
  at: Iso;
}
