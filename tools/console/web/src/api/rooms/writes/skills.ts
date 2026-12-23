// Room skills (contract 4.4). Importing into a room reuses the skills api's import and review.
import { postRoom } from "../request";
import { flag } from "../parse";

/** Approves a skill at the digest you reviewed. */
export const approveRoomSkill = (room: string, name: string, digest: string) =>
  postRoom(room, "skill-approve", { name, digest });

/** Takes an approval back. */
export const unapproveRoomSkill = (room: string, name: string) =>
  postRoom(room, "skill-unapprove", { name });

/** Turns auto-approve for this room on or off. */
export const setSkillAutoApprove = (room: string, on: boolean) =>
  postRoom(room, "skill-auto", { on }, (reply) => ({ autoApprove: flag(reply.autoApprove) }));

/** Adds a reviewed, waiting import to the room. */
export const importRoomSkill = (
  room: string,
  body: { name: string; digest: string; replace?: boolean },
) => postRoom(room, "skill-import", body);
