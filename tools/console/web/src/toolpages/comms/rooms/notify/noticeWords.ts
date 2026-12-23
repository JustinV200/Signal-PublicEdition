// A desktop notification's words. The title is only the console's; each body line starts with
// the console's own words, and what a member wrote (a name, a text, paths) comes last.
import type { RoomNotice } from "../../../../api/rooms";
import { keyedName, plainName } from "../../../../rooms";
import { visiblePath, visibleText } from "../../../../ui";

export interface NoticeWords {
  title: string;
  body: string;
}

const SHOWN_PATHS = 2;

/** The key, then the name. Without a key, never the name alone. */
function whoWords({ who, whoKey }: RoomNotice): string {
  return whoKey ? keyedName({ name: who, keyShort: whoKey }) : "someone (key not known)";
}

/** Whom an overlap or conflict is with (contract Amendment 23). */
function otherSide(notice: RoomNotice): string {
  if (notice.withMain === true) return "main";
  if (notice.who || notice.whoKey) return whoWords(notice);
  return notice.withMain === false ? "someone who can't be looked up any more" : "someone or main";
}

/** A chat or agent message: who, then their text on one line. */
function said(notice: RoomNotice): string[] {
  const isAgent = notice.thread === "agent";
  // One line, and no run of spaces that could push the words onto a line of their own.
  const text = visibleText(notice.text).shown.replace(/\s+/g, " ").trim();
  const from = `${isAgent ? "Posted by" : "From"}: ${whoWords(notice)}`;
  return text ? [from, `${isAgent ? "The text" : "They wrote"}: ${text}`] : [from];
}

/** An overlap or conflict: with whom, then the first paths. */
function clash(notice: RoomNotice): string[] {
  const lines = [`With: ${otherSide(notice)}`];
  const paths = notice.paths.slice(0, SHOWN_PATHS).map(visiblePath).join(", ");
  const more = notice.morePaths || notice.paths.length > SHOWN_PATHS ? " and more" : "";
  if (paths) lines.push(`Files: ${paths}${more}`);
  return lines;
}

/** The title and the lines after `Room:`; null for a kind that only goes to Recent activity. */
function parts(notice: RoomNotice): [string, string[]] | null {
  switch (notice.kind) {
    case "message": {
      const isAgent = notice.thread === "agent";
      const title = isAgent ? "New in a room's agent thread" : "New message in a room";
      return [title, said(notice)];
    }
    case "mention":
      return ["You were mentioned in a room", said(notice)];
    case "join_request":
      return [
        "Someone asks to join a room",
        ["Open the room to look at the request.", `Asked by: ${whoWords(notice)}`],
      ];
    case "share_waiting":
      return [
        "A file is waiting for your check",
        ["Your agent wants to share it. Open the room to look."],
      ];
    case "kick":
      return notice.isMe === true ? ["You were removed from a room", []] : null;
    case "overlap":
      return ["Overlap in a room's code", clash(notice)];
    case "conflict":
      return ["Conflict in a room's code", clash(notice)];
    default:
      return null;
  }
}

/** The notification for one notice; null when it doesn't get one. */
export function noticeWords(notice: RoomNotice): NoticeWords | null {
  const found = parts(notice);
  if (!found) return null;
  const [title, lines] = found;
  return { title, body: [`Room: ${plainName(notice.roomName)}`, ...lines].join("\n") };
}
