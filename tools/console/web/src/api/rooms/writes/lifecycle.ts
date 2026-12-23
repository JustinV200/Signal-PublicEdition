// Create, join, leave, end, ownership and votes (contract 4.4).
import { postRoom, postRooms } from "../request";
import { dict, flag, joinState, required, text, textOrNull } from "../parse";
import type { Dict } from "../../parseFields";
import { changed } from "./members";
import type { CreatedRoom, JoinReply, LeaveReply, ReportTick, RoomMode } from "../types";

const joinReply = (reply: Dict): JoinReply => ({
  join: required(reply.join, joinState),
  reportWords: text(reply.reportWords),
});

/** Makes a room; the reply's recovery code is a secret. */
export const createRoom = (body: {
  name: string;
  mode: RoomMode;
  email: string;
  emailConsent: true;
}) =>
  postRooms("create", body, (reply): CreatedRoom => ({
    room: text(reply.room),
    name: text(reply.name),
    folder: text(reply.folder),
    recoveryCode: text(reply.recoveryCode),
    recoveryKey: textOrNull(reply.recoveryKey),
  }));

/** Asks to join with a code. */
export const joinRoom = (code: string) => postRooms("join", { code }, joinReply);

/** Signs the request to join; `summary` is the hash that was shown. */
export const confirmJoin = (
  room: string,
  body: {
    summary: string;
    email: string;
    emailConsent: boolean;
    trustConfirm: boolean;
    optIn: ReportTick[];
  },
) => postRoom(room, "join-confirm", body, joinReply);

/** Gives up a join. */
export const cancelJoin = (room: string) =>
  postRoom(room, "join-cancel", {}, (reply) => ({
    outcome: (["forgotten", "left", "withdrawn"] as const).find((o) => o === reply.outcome) ?? null,
  }));

/** Starts joining from an invite. */
export const acceptInvite = (invite: string, inviter: string) =>
  postRooms("invites/accept", { invite, inviter }, joinReply);

/** Turns an invite down. */
export const declineInvite = (invite: string, inviter: string) =>
  postRooms("invites/decline", { invite, inviter });

/** Votes on a join request. */
export const voteOnJoin = (
  room: string,
  request: string,
  choice: "approve" | "deny" | "override",
) => postRoom(room, "vote", { request, choice });

/** Hands the room to another member. */
export const transferRoom = (
  room: string,
  body: { to: string; stayManager: boolean; recoveryCode: string },
) => postRoom(room, "transfer", body);

/** Stops being owner. */
export const stepDown = (room: string, body: { stayManager: boolean; recoveryCode: string }) =>
  postRoom(room, "step-down", body);

/** Leaves the room. */
export const leaveRoom = (room: string, body: { deleteCopy: boolean; recoveryCode?: string }) =>
  postRoom(room, "leave", body, (reply): LeaveReply => ({
    deleted: flag(dict(reply).deleted),
    words: text(reply.words),
    ...changed(reply),
  }));

/** Ends the room for everyone. */
export const endRoom = (room: string) => postRoom(room, "end", {}, changed);

/**
 * The waiting code. Reading never deletes it (Amendment 55): Done calls `saveRecoveryCode`
 * with its `recoveryKey`. With no key there is nothing to send.
 */
export const readRecoveryCode = (room: string) =>
  postRoom(room, "recovery-code", {}, (reply) => ({
    recoveryCode: textOrNull(reply.recoveryCode),
    recoveryKey: textOrNull(reply.recoveryKey),
  }));

/** `key` is the one that came with the code shown, never one read later. */
export const saveRecoveryCode = (room: string, key: string) =>
  postRoom(room, "recovery-saved", { key });

/** Remembers which room to open next time. */
export const setLastOpen = (room: string | null) => postRooms("last-open", { room });
