// Rooms-wide and per-room settings, the agent's access, mode, opt-in and the owner key
// (contract 4.4).
import { postRoom, postRooms } from "../request";
import {
  access,
  dict,
  memberRelay,
  parseRoomsSettings,
  relayLimits,
  reportOptIn,
  rotatePlan,
  text,
  textOrNull,
} from "../parse";
import type { Payer, RelayLimits, RoomMode, RoomsSettings } from "../types";
import { changed } from "./members";

/** Saves relays or the typing and receipt switches. */
export const setRoomsSettings = (
  body: Partial<Pick<RoomsSettings, "relays" | "sendTyping" | "sendReceipts">>,
) => postRooms("settings", body, (reply) => ({ settings: parseRoomsSettings(reply.settings) }));

/** Changes the room's mode. */
export const setRoomMode = (room: string, mode: RoomMode) =>
  postRoom(room, "mode", { mode }, changed);

/** Opts in to the room's higher mode. */
export const optIn = (room: string, summary: string, trustConfirm: boolean) =>
  postRoom(room, "opt-in", { summary, trustConfirm });

export type RoomSettingChange =
  | { key: "name"; value: string }
  /** Never back to the default: the daemon takes only text. */
  | { key: "model"; value: string }
  /** `was` is the payer the page showed: a changed one is refused. */
  | { key: "payer"; value: Payer; was: Payer | null };

/** Changes the room's name, model or payer. */
export const changeSetting = (room: string, change: RoomSettingChange) =>
  postRoom(room, "setting", change, changed);

/**
 * One per call: an addition may wait for the desktop, and a removal must not wait with it.
 * Removing some picks can answer `changed_meanwhile`: nothing changed, so read again, and the
 * same click may be made at once.
 */
export type AccessChange =
  | { addPicks: string[] }
  | { removePicks: string[] }
  | { noTools: true }
  | { fullAuto: boolean }
  | { contribute: boolean };

/** Sets what the room agent may do on this PC. */
export const setAccess = (room: string, change: AccessChange) =>
  postRoom(room, "access", change, (reply) => ({ access: access(dict(reply.access)) }));

/**
 * One part of your join report on or off, with its content when that was edited; or nothing
 * shared at all. `files` are full paths on this PC.
 */
export type ReportChange =
  | { part: "files"; on: boolean; files?: string[] }
  | { part: "information"; on: boolean; information?: string }
  | { part: "scripts"; on: boolean; scripts?: { name: string; about: string | null }[] }
  | { nothing: true };

/** Saves what your join report shares. */
export const saveReport = (room: string, change: ReportChange) =>
  postRoom(room, "report", change, (reply) => ({ optIn: reportOptIn(dict(reply.optIn)) }));

/** Saves your email with your consent. */
export const setEmail = (room: string, email: string) =>
  postRoom(room, "email", { email, consent: true }, (reply) => ({ email: text(reply.email) }));

/** Turns relaying for members on or off. */
export const setMemberRelay = (room: string, on: boolean) =>
  postRoom(room, "relay", { on }, (reply) => ({ relay: memberRelay(dict(reply.relay)) }));

/** Caps what relaying may use. */
export const setRelayLimits = (limits: RelayLimits) =>
  postRooms("relay-limits", limits, (reply) => relayLimits(reply));

/** What replacing the owner key would undo. */
export const planRotate = (room: string, body: { parent?: string; lastItem?: string }) =>
  postRoom(room, "rotate-plan", body, (reply) => ({ plan: rotatePlan(dict(reply.plan)) }));

/** The reply's recovery code is the new one, a secret; see `readRecoveryCode` for its key. */
export const rotateKey = (
  room: string,
  body: { recoveryCode: string; parent?: string; lastItem?: string },
) =>
  postRoom(room, "rotate", body, (reply) => ({
    recoveryCode: text(reply.recoveryCode),
    recoveryKey: textOrNull(reply.recoveryKey),
  }));
