// Shared wire types of the rooms routes (rooms contract part 6). The server is the source of
// truth; names, labels and every other quoted string here are untrusted text.

/** ISO UTC text. */
export type Iso = string;
export type RoomMode = "full_trust" | "secure" | "read_only_agent" | "chat_only";
export type Role = "owner" | "manager" | "member";
export type Grant = "invite" | "approve_joins" | "settings" | "shared_files";
export type Power = "invite" | "shared_files" | "clear";
export type PersonLabel = "you" | "known" | "different_key" | "new";
export type ReportTick = "files" | "information" | "scripts";
export type ThreadName = "chat" | "agent";

/** A member by key, named only by what they or their reports say. */
export interface NamedKey {
  key: string;
  name: string;
  /** The first two key groups, or the whole key when two members share them; "" when not known. */
  keyShort: string;
  /** "" when not known. */
  keyFull: string;
}

export interface Person {
  key: string;
  keyShort: string;
  keyFull: string;
  /** Untrusted; null when they gave none (show keyShort). */
  name: string | null;
  role: Role | null;
  label: PersonLabel | null;
  /** The daemon's words for the label, e.g. "known: you share Ops"; "" when none. */
  labelText: string;
}
