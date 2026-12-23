// Opening synced files on this PC, and the held deletes (contract 4.4, Amendment 6).
import { numberOrNull } from "../../parseFields";
import { count as sentCount } from "../parse";
import { postRoom } from "../request";

/** Opens a synced file on this PC. */
export const openRoomFile = (room: string, path: string) => postRoom(room, "file-open", { path });

/** Shows a synced file in its folder. */
export const showRoomFile = (room: string, path: string) => postRoom(room, "file-show", { path });

/**
 * Deletes the held files for every member; `count` is the one shown, so a changed set is
 * refused. `sent` may be fewer than `count`: ask again for the rest, never by itself. `held`
 * is what still waits, null when it couldn't be read.
 */
export const sendDeletes = (room: string, count: number) =>
  postRoom(room, "deletes-send", { count }, (reply) => ({
    sent: sentCount(reply.sent),
    held: numberOrNull(reply.held),
  }));

/**
 * Asks other members for the held files again; it only starts. `restored` is how many were
 * asked for: they arrive later, and only the ones a member who is online already holds.
 */
export const restoreDeletes = (room: string) =>
  postRoom(room, "deletes-restore", {}, (reply) => ({ restored: sentCount(reply.restored) }));
