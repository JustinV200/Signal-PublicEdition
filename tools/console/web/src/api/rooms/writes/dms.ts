// Direct messages (contract Amendments 53 and 63). The reply's flags are what the daemon did.
import { postRoom, postRooms } from "../request";
import { flag, text } from "../parse";

/** Opens the direct message with a person, accepting theirs if they asked first. */
export const openDm = (member: string) =>
  postRooms("dm", { member }, (reply) => ({ room: text(reply.room) }));

/** Says yes to a shared folder, or turns it off for both. */
export const setDmFolder = (room: string, folder: boolean) =>
  postRoom(room, "dm-mode", { folder }, (reply) => ({
    folder: flag(reply.folder),
    you: flag(reply.you),
    them: flag(reply.them),
  }));

/** Ends a DM for both; `block` also blocks the person, which `blockPerson` can't do while a
 *  DM with them is open. */
export const endDm = (room: string, block: boolean) =>
  postRoom(room, "dm-end", { block }, (reply) => ({
    ended: flag(reply.ended),
    blocked: flag(reply.blocked),
  }));

/** Blocks a person you have no open DM with, or unblocks anyone. */
export const blockPerson = (member: string, on: boolean) =>
  postRooms("dm-block", { member, on }, (reply) => ({ blocked: flag(reply.blocked) }));
