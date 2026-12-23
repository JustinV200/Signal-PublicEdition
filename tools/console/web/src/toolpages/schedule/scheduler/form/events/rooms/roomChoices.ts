// What the room event's Room and Sender selects offer and say, from the reads and the saved ids.
// A saved id is always one of the options, so a filter is never dropped by a read. Names are
// other people's words: each comes after a short key, cleaned and quoted. Pure.
import type { Member, RoomRow } from "../../../../../../api/rooms";
import { plainName } from "../../../../../../rooms";
import type { SelectOption } from "../../../../../../ui";
import type { ReadOf } from "./useRoomReads";

/** A hint line; a warning is drawn with its mark. */
export interface FieldHint {
  words: string;
  isWarning: boolean;
}

const SHORT_ID_CHARS = 8;
/** "Any room" leaves direct messages out, so our words always say so. */
export const ANY_ROOM_WORDS = "any room (not direct messages)";
/**
 * The console's own words after a name are always in brackets, and names lose theirs (plain,
 * full-width, small, superscript and subscript). A few letters that only resemble brackets or
 * quotes still pass.
 */
const BRACKETS = /[()\uFF08\uFF09\uFE59\uFE5A\u207D\u207E\u208D\u208E]/gu;
/** Marks of every quote style, so a name doesn't seem to end its own quotes. */
const QUOTES = /\p{Quotation_Mark}/gu;
const NO_NAME_WORDS = "(no name given)";
/** Rooms you're out of: their messages can't arrive. */
const OVER_STATES: ReadonlySet<RoomRow["standing"]["state"]> = new Set([
  "left",
  "removed",
  "ended",
]);

/** The first 8 characters of a room id or member key, as the scheduler words them. */
export function shortId(id: string): string {
  return id.slice(0, SHORT_ID_CHARS);
}

/**
 * A sender's raw key cut short, as the scheduler's preview and run titles name them today. The
 * one place the form takes it from, to be dropped when the scheduler shows fingerprints.
 */
const rawSenderShort = (key: string) => shortId(key);

/** `<short key> "<name>"`: our own words stand in brackets, outside the quotes. */
export function namedLabel(short: string, name: string | null): string {
  if (!name) return `${short} ${NO_NAME_WORDS}`;
  // The isolates keep a right-to-left name from moving the key or our words (an <option> can't hold <bdi>).
  // Brackets go first: `plainName` words a name with nothing left as `(no name)`, which is ours.
  const shown = plainName(name.replace(BRACKETS, "")).replace(QUOTES, "'");
  return `${short} "\u2068${shown}\u2069"`;
}

/** `options`, with the saved value first under `label` when they lack it. */
function withSaved(options: SelectOption[], saved: string, label: string): SelectOption[] {
  if (saved === "" || options.some(({ value }) => value === saved)) return options;
  return [{ value: saved, label }, ...options];
}

const isOffered = (room: RoomRow, saved: string) =>
  room.id === saved || !OVER_STATES.has(room.standing.state);

/** The rooms you're in, plus the saved one whatever became of it. */
export function roomOptions(rooms: ReadOf<RoomRow[]>, saved: string): SelectOption[] {
  const listed =
    rooms.status === "ready"
      ? rooms.data
          .filter((room) => isOffered(room, saved))
          .map((room) => ({ value: room.id, label: namedLabel(shortId(room.id), room.name) }))
      : [];
  const words = {
    idle: "(reading its name…)",
    reading: "(reading its name…)",
    failed: "(couldn't check its name)",
    ready: "(unknown: not on this PC)",
  }[rooms.status];
  return withSaved(listed, saved, `${shortId(saved)} ${words}`);
}

/** Why the saved sender has no name to show. */
function unnamedSenderWords(members: ReadOf<Member[]>, room: string, saved: string): string {
  if (room === "") return "(name not shown: no room picked)";
  if (members.status === "reading") return "(reading the name…)";
  if (members.status !== "ready") return "(couldn't check the name)";
  return members.data.some(({ key, you }) => you && key === saved)
    ? "(you: your own messages never start it)"
    : "(unknown: not in this room)";
}

/** The picked room's members but you, plus the saved sender whoever they are. */
export function senderOptions(
  members: ReadOf<Member[]>,
  room: string,
  saved: string,
): SelectOption[] {
  const listed =
    members.status === "ready"
      ? members.data
          .filter(({ you }) => !you)
          .map(({ key, keyShort, name }) => ({
            value: key,
            label: namedLabel(keyShort || rawSenderShort(key), name),
          }))
      : [];
  const unlisted = `${rawSenderShort(saved)} ${unnamedSenderWords(members, room, saved)}`;
  return withSaved(listed, saved, unlisted);
}

const plain = (words: string): FieldHint => ({ words, isWarning: false });
const warn = (words: string): FieldHint => ({ words: `! ${words}`, isWarning: true });

/** The line under Room. */
export function roomHint(rooms: ReadOf<RoomRow[]>, saved: string, isSetUp: boolean): FieldHint {
  if (rooms.status === "failed") {
    const why = isSetUp
      ? `Couldn't read your rooms: ${rooms.words}.`
      : "Rooms isn't set up on this PC.";
    return plain(
      `${why} ${saved ? "The saved room is kept." : `Only ${ANY_ROOM_WORDS} can be picked.`}`,
    );
  }
  if (rooms.status !== "ready") return plain("Reading your rooms…");
  const row = rooms.data.find(({ id }) => id === saved);
  if (saved && !row) {
    return warn(
      "This room isn't on this PC, so its messages can't start this schedule. It stays saved until you pick another.",
    );
  }
  if (row && OVER_STATES.has(row.standing.state)) {
    return warn(
      "You're no longer in this room, or it has ended, so its messages can't start this schedule.",
    );
  }
  if (saved) return plain("Only messages in this room.");
  if (!rooms.data.some((room) => isOffered(room, saved))) {
    return plain(
      "You're in no rooms yet. Any room (not direct messages) covers the ones you join later.",
    );
  }
  return plain("messages in every room you're in, not direct messages");
}

/** The line under Sender once the room's members are known. */
function knownSenderHint(members: Member[], saved: string): FieldHint {
  if (!saved) return plain("anyone: every member but you");
  const member = members.find(({ key }) => key === saved);
  if (!member) {
    return warn(
      "This member isn't in this room now, so nothing they write there starts this schedule. They stay saved until you pick another.",
    );
  }
  if (member.you) return warn("That's you. Your own messages never start a schedule.");
  return plain(`The preview and the run history call them ${rawSenderShort(member.key)}.`);
}

/** The line under Sender. */
export function senderHint(members: ReadOf<Member[]>, room: string, saved: string): FieldHint {
  if (room === "") {
    return plain(
      saved
        ? `Only this member, in ${ANY_ROOM_WORDS}.`
        : "Anyone. To pick one person, pick a room first.",
    );
  }
  if (members.status === "ready") return knownSenderHint(members.data, saved);
  if (members.status === "reading") return plain("Reading the members…");
  const why =
    members.status === "failed"
      ? `Couldn't read this room's members: ${members.words}.`
      : "This room's members can't be listed.";
  return plain(`${why} ${saved ? "The saved sender is kept." : "Only anyone can be picked."}`);
}
