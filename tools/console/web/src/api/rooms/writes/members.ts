// Join codes, invites, grants, roles and removal (contract 4.4).
import { postRoom } from "../request";
import type { Dict } from "../../parseFields";
import { flag, text } from "../parse";
import type { Grant, NewCode, Power } from "../types";

/** Makes a join code. */
export const createCode = (room: string, expiresIn: 900 | 3600 | 86400) =>
  postRoom(room, "code-create", { expiresIn }, (reply): NewCode => ({
    code: text(reply.code),
    codeId: text(reply.codeId),
    publicPart: text(reply.publicPart),
    expiresAt: text(reply.expiresAt),
  }));

/** Closes a join code. */
export const revokeCode = (room: string, codeId: string) =>
  postRoom(room, "code-revoke", { codeId });

/** Invites a known person. */
export const invitePerson = (room: string, member: string) =>
  postRoom(room, "invite", { member }, (reply) => ({ delivered: flag(reply.delivered) }));

/** Asks an inviter to invite someone. */
export const suggestPerson = (room: string, member: string) =>
  postRoom(room, "suggest", { member });

/**
 * A signing write's `also`: what else changed (Amendments 32 and 35). Null when it is missing
 * or any of it is odd, which must never read as "nothing else".
 */
export const alsoLines = (value: unknown): string[] | null =>
  Array.isArray(value) && value.every((line) => typeof line === "string") ? value : null;

/** What a signing write's success adds. */
export const changed = (reply: Dict) => ({ also: alsoLines(reply.also) });

/**
 * `grants` is the full set. A refusal's `body.saved` lists the ones that did change, and
 * `body.also` what else did.
 */
export const setGrants = (room: string, member: string, grants: Grant[]) =>
  postRoom(room, "grants", { member, grants }, changed);

/** Sets a manager's powers (the full set). */
export const setPowers = (room: string, member: string, powers: Power[]) =>
  postRoom(room, "powers", { member, powers }, changed);

/** Removes a member. */
export const kickMember = (room: string, member: string) =>
  postRoom(room, "kick", { member }, changed);
/** Makes a member a manager. */
export const promoteMember = (room: string, member: string) =>
  postRoom(room, "promote", { member }, changed);
/** Makes a manager a member. */
export const demoteMember = (room: string, member: string) =>
  postRoom(room, "demote", { member }, changed);
/** Lets a removed member back. */
export const reinstateMember = (room: string, member: string) =>
  postRoom(room, "reinstate", { member }, changed);
