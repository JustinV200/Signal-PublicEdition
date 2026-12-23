// The room list's and the tab's words (spec 2, 4).
import type { JoiningRow, RoomRow, RoomsListing, Unread } from "../../api/rooms";
import { FULL_AUTO_WORDS, MODE_NAMES, plainName, UNCHECKED_WORDS } from "./roomWords";
import { liveFacts, standingWords } from "./standingWords";

/** `3 new`, `@ 1 mention`, `@ 1 mention · 4 new`; "" when read or unknown. The row draws `●`. */
export function unreadWords(unread: Unread | null): string {
  if (!unread) return "";
  // Mentions are already counted inside chat and agent.
  const total = unread.chat + unread.agent;
  const fresh = total > 0 ? `${total} new` : "";
  if (unread.mentions <= 0) return fresh;
  const mentions = `@ ${unread.mentions} ${unread.mentions === 1 ? "mention" : "mentions"}`;
  return total > unread.mentions ? `${mentions} · ${fresh}` : mentions;
}

/** `3 of 4 online`; "" when presence can't be read. */
export function onlineWords(online: number | null, members: number | null): string {
  return online === null || members === null ? "" : `${online} of ${members} online`;
}

/** The Rooms tab's words: votes beat files waiting for a check, which beat unread messages. */
export function roomsTabWords(listing: RoomsListing): string {
  // Not known to be none, so it isn't left out.
  if (listing.toVote === null) return "? couldn't check votes";
  if (listing.toVote > 0) return `${listing.toVote} to vote`;
  const asking = listing.dmRequests.length;
  if (asking > 0) return `${asking} ${asking === 1 ? "wants" : "want"} to message you`;
  const files = sharesWords(
    listing.rooms.reduce((sum, room) => sum + (room.sharesWaiting ?? 0), 0),
  );
  if (files) return files;
  if (listing.unread > 0) return `${listing.unread} new`;
  return listing.unchecked.includes("unread") ? "? couldn't check for new messages" : "";
}

/** `◆ N file(s) to check`'s words. */
export function sharesWords(count: number | null): string {
  return count !== null && count > 0 ? `${count} ${count === 1 ? "file" : "files"} to check` : "";
}

/** Whether any of a row's checks failed: never shown as none or off. */
export const isUnchecked = (row: RoomRow): boolean =>
  row.unchecked.length > 0 ||
  row.toVote === null ||
  row.sharesWaiting === null ||
  row.fullAuto === null;

/** A row's `3 of 4 online`; "" when the standing or a failing list makes it stale. */
export const rowOnline = (row: RoomRow, isStale = false): string =>
  !isStale && liveFacts(row.standing.state).presence ? onlineWords(row.online, row.members) : "";

/** A room row read out in one go; `note` is the row's extra flag. */
export function rowLabel(row: RoomRow, note: string | null = null, isStale = false): string {
  const parts = [
    plainName(row.name),
    unreadWords(row.unread),
    row.mode ? MODE_NAMES[row.mode] : "",
    rowOnline(row, isStale),
    (row.toVote ?? 0) > 0 ? `${row.toVote} to vote` : "",
    sharesWords(row.sharesWaiting),
    row.fullAuto ? FULL_AUTO_WORDS : "",
    isUnchecked(row) ? UNCHECKED_WORDS : "",
    // The flag word doesn't depend on the time.
    standingWords(row.standing, 0)?.flag ?? "",
    note ?? "",
  ];
  return parts.filter(Boolean).join(", ");
}

/** Where your own pending join stands. */
export function joiningWords(row: JoiningRow): string {
  switch (row.stage) {
    case "requested":
    case "syncing": {
      const left = row.votesLeft;
      return left ? `waiting for ${left} ${left === 1 ? "vote" : "votes"}` : "joining";
    }
    case "summary":
    case "confirm_again":
      return "check it before joining";
    case "withdrawn":
      return "cancelled, members can still vote";
    case "joined":
      return "joining";
    case "left":
      return "You left this room";
    case "removed":
      return "You were removed from this room";
    case "ended":
      return "This room has ended";
    case "unknown":
    case null:
      return "? couldn't check where this stands";
    default:
      return row.stage; // denied, refused
  }
}
